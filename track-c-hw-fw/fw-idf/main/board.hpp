#pragma once
// Owns the ESP-IDF bus objects and the fw-common drivers built on them. Each init_* is called once by the task
// that uses it; a failed init is reported to that task, which logs and exits while boot continues.
// Non-movable: the drivers hold references to the bus members.
#include "bny_bus.hpp"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "esp_buses.hpp"
#include "esp_err.h"
#include "immovable.hpp"
#include "ina226.hpp"
#include "lsm6dsv16x.hpp"
#include "sts_bus.hpp"
#include <array>
#include <optional>

namespace bnyfw {

class Board : private Immovable {
   public:
    Board() = default;

    // SERVO_EN low first at boot: the servo rail stays off.
    [[nodiscard]] esp_err_t init_servo_en();
    // GPIO ISR service on the control core, so every sensor interrupt is handled next to the IMU task.
    [[nodiscard]] esp_err_t init_gpio_isr_service();
    // Ears: LEDC 50 Hz at duty 0 (idle); no ear motion until the engineer's go.
    [[nodiscard]] esp_err_t init_ears();

    // Build SPI3 + the bound IMU driver. Call once, before imu().
    [[nodiscard]] bny::BusResult<void> init_imu();
    [[nodiscard]] bny::Lsm6dsv16x<EspSpiBus>& imu() {
        return *imu_;
    }

    // Build the I2C bus + INA226 driver (mainboard shunt and range: bny::InaConfig defaults).
    [[nodiscard]] bny::BusResult<void> init_ina();
    [[nodiscard]] bny::Ina226<EspI2cBus>& ina() {
        return *ina_;
    }

    // Install both servo UARTs (bus L, bus R) and their STS drivers.
    [[nodiscard]] bny::BusResult<void> init_servo_buses();
    [[nodiscard]] std::array<bny::StsBus<EspUartBus>, 2>& servo_buses() {
        return *sts_;
    }

   private:
    spi_device_handle_t imu_dev_ = nullptr;
    i2c_master_bus_handle_t ina_i2c_bus_ = nullptr;
    i2c_master_dev_handle_t ina_dev_ = nullptr;

    std::optional<EspSpiBus> imu_bus_;
    std::optional<bny::Lsm6dsv16x<EspSpiBus>> imu_;

    std::optional<EspI2cBus> ina_bus_;
    std::optional<bny::Ina226<EspI2cBus>> ina_;

    std::optional<std::array<EspUartBus, 2>> servo_bus_objs_;
    std::optional<std::array<bny::StsBus<EspUartBus>, 2>> sts_;
};

} // namespace bnyfw
