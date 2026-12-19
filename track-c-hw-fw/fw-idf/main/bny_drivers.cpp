#include "bny_drivers.hpp"
#include "freertos/FreeRTOS.h"
#include <cstring>

namespace bnyhw {
namespace {

// --- LSM6DSV16X over SPI3: one full-duplex spi_device_transmit per xfer ---
int lsm_xfer(void* ctx, const uint8_t* tx, uint8_t* rx, size_t n) {
    auto* c = static_cast<LsmSpiCtx*>(ctx);
    if (!c || !c->dev || !tx || !rx || n == 0) return -1;
    spi_transaction_t t{};
    t.length = n * 8;
    t.tx_buffer = tx;
    t.rx_buffer = rx;
    return spi_device_transmit(c->dev, &t) == ESP_OK ? (int)n : -1;
}

// --- INA226 over I2C master: reg pointer byte + MSB-first data ---
constexpr size_t kInaMaxWrite = 31; // reg byte + data fits one stack buffer
constexpr int kInaTimeoutMs = 100;

int ina_reg_read(void* ctx, uint8_t addr, uint8_t reg, uint8_t* buf, size_t n) {
    auto* c = static_cast<InaI2cCtx*>(ctx);
    if (!c || !c->dev || addr != c->addr || !buf || n == 0) return -1;
    return i2c_master_transmit_receive(c->dev, &reg, 1, buf, n, kInaTimeoutMs) == ESP_OK ? 0 : -1;
}

int ina_reg_write(void* ctx, uint8_t addr, uint8_t reg, const uint8_t* buf, size_t n) {
    auto* c = static_cast<InaI2cCtx*>(ctx);
    if (!c || !c->dev || addr != c->addr || !buf || n == 0 || n > kInaMaxWrite) return -1;
    uint8_t b[1 + kInaMaxWrite];
    b[0] = reg;
    std::memcpy(b + 1, buf, n);
    return i2c_master_transmit(c->dev, b, n + 1, kInaTimeoutMs) == ESP_OK ? 0 : -1;
}

// --- STS3215 half-duplex buses over IDF UART + TX_EN_N (active-low OE#) ---
// Buffering choice: uart_driver_install in IDF6 has no DMA mode (the DMA UHCI
// controller is a separate driver with its own packet API, built for bulk
// streams). The standard driver gives interrupt-driven HW FIFO + RX/TX ring
// buffers, which is plenty for 6-byte ping replies and <64-byte future sync
// packets at 1 Mbaud, so we install 256 B ring buffers each way.
constexpr int kUartRxBuf = 256;
constexpr int kUartTxBuf = 256;
constexpr int kStsBaud = 1000000;

int sts_write(void* ctx, const uint8_t* d, size_t n) {
    auto* c = static_cast<StsUartCtx*>(ctx);
    if (!c || !d || n == 0) return -1;
    gpio_set_level(c->tx_en_n, 0); // TX enabled (1OE# low)
    const int written = uart_write_bytes(c->uart, d, n);
    TickType_t wait_ticks = pdMS_TO_TICKS(10); // >> longest packet at 1 Mbaud
    if (wait_ticks == 0) wait_ticks = 1;
    const esp_err_t tx_rc = uart_wait_tx_done(c->uart, wait_ticks);
    gpio_set_level(c->tx_en_n, 1); // back to RX before any reply can arrive
    return (written == (int)n && tx_rc == ESP_OK) ? (int)n : -1;
}

int sts_read(void* ctx, uint8_t* d, size_t n, uint32_t timeout_us) {
    auto* c = static_cast<StsUartCtx*>(ctx);
    if (!c || !d || n == 0) return 0;
    // timeout_us -> ticks, rounded up, at least 1 tick (sts_bus asks 600 us;
    // at the 100 Hz tick that is 1 tick = 10 ms, see main.cpp note).
    uint32_t ticks = (uint32_t)(((uint64_t)timeout_us * (uint64_t)configTICK_RATE_HZ + 999999u) / 1000000u);
    if (ticks == 0) ticks = 1;
    const int got = uart_read_bytes(c->uart, d, (uint32_t)n, ticks);
    return got < 0 ? 0 : got;
}

} // namespace

int lsm_spi_hal_init(lsm_hal_t* hal, LsmSpiCtx* ctx, spi_device_handle_t dev) {
    if (!hal || !ctx || !dev) return -1;
    *ctx = {dev};
    hal->ctx = ctx;
    hal->xfer = lsm_xfer;
    return 0;
}

int ina_i2c_hal_init(ina_hal_t* hal, InaI2cCtx* ctx, i2c_master_dev_handle_t dev, uint8_t addr) {
    if (!hal || !ctx || !dev) return -1;
    *ctx = {dev, addr};
    hal->ctx = ctx;
    hal->reg_read = ina_reg_read;
    hal->reg_write = ina_reg_write;
    return 0;
}

int sts_uart_init(
    sts_hal_t* hal, StsUartCtx* ctx, uart_port_t uart, gpio_num_t tx_pin, gpio_num_t rx_pin, gpio_num_t tx_en_n) {
    if (!hal || !ctx || tx_en_n == GPIO_NUM_NC) return -1;
    *ctx = {uart, tx_en_n};
    hal->ctx = ctx;
    hal->write = sts_write;
    hal->read = sts_read;

    // OE# high (RX, TX buffer Hi-Z) before the UART takes the pins: the bus
    // stays in RX through install, whatever the TX line does meanwhile.
    gpio_config_t en{};
    en.pin_bit_mask = 1ULL << (int)tx_en_n;
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    if (gpio_config(&en) != ESP_OK) return -1;
    gpio_set_level(tx_en_n, 1);

    uart_config_t cfg{};
    cfg.baud_rate = kStsBaud;
    cfg.data_bits = UART_DATA_8_BITS;
    cfg.parity = UART_PARITY_DISABLE;
    cfg.stop_bits = UART_STOP_BITS_1;
    cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    cfg.rx_flow_ctrl_thresh = 0;
    cfg.rx_glitch_filt_thresh = 0;
    cfg.source_clk = UART_SCLK_DEFAULT;
    if (uart_param_config(uart, &cfg) != ESP_OK) return -1;
    if (uart_driver_install(uart, kUartRxBuf, kUartTxBuf, 0, nullptr, 0) != ESP_OK) return -1;
    return uart_set_pin(uart, (int)tx_pin, (int)rx_pin, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) == ESP_OK ? 0 : -1;
}

} // namespace bnyhw
