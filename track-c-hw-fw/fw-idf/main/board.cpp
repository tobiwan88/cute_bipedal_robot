#include "board.hpp"

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_err.h"
#include "esp_log.h"
#include "pins.hpp"

static const char* TAG = "bunny";

namespace bnyfw {

void Board::init_servo_en() {
    gpio_config_t en{};
    en.pin_bit_mask = 1ULL << (int)bny_pins::PIN_SERVO_EN;
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    ESP_ERROR_CHECK(gpio_config(&en));
    gpio_set_level(bny_pins::PIN_SERVO_EN, 0);
}

void Board::init_ears() {
    ledc_timer_config_t timer{};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.duty_resolution = LEDC_TIMER_10_BIT;
    timer.timer_num = LEDC_TIMER_0;
    timer.freq_hz = 50;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    const gpio_num_t pins[2] = {bny_pins::PIN_EAR_L_PWM, bny_pins::PIN_EAR_R_PWM};
    const ledc_channel_t chans[2] = {LEDC_CHANNEL_0, LEDC_CHANNEL_1};
    for (int i = 0; i < 2; ++i) {
        ledc_channel_config_t ch{};
        ch.gpio_num = (int)pins[i];
        ch.speed_mode = LEDC_LOW_SPEED_MODE;
        ch.channel = chans[i];
        ch.timer_sel = LEDC_TIMER_0;
        ch.duty = 0;
        ch.hpoint = 0;
        ESP_ERROR_CHECK(ledc_channel_config(&ch));
    }
    ESP_LOGI(TAG, "ears idle (duty 0)");
}

} // namespace bnyfw
