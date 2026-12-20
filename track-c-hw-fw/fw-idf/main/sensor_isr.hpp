#pragma once
// GPIO-event ISR installer for the sensor tasks; needs Board::init_gpio_isr_service first. Any failure returns
// false; callers log and keep polling.
#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"

namespace bnyfw::detail {

enum class PullUp { Disabled, Enabled };

// ISR body shared by the sensor tasks: arg points at the waiting task's handle.
inline void IRAM_ATTR wake_task_isr(void* arg) {
    const TaskHandle_t task = *static_cast<TaskHandle_t*>(arg);
    if (!task) return;
    BaseType_t woken = pdFALSE;
    vTaskNotifyGiveFromISR(task, &woken);
    if (woken == pdTRUE) portYIELD_FROM_ISR();
}

inline bool
install_gpio_event_isr(gpio_num_t pin, gpio_int_type_t intr_type, gpio_isr_t handler, void* arg, PullUp pull_up) {
    gpio_config_t cfg{};
    cfg.pin_bit_mask = pins::pin_mask(pin);
    cfg.mode = GPIO_MODE_INPUT;
    cfg.pull_up_en = pull_up == PullUp::Enabled ? GPIO_PULLUP_ENABLE : GPIO_PULLUP_DISABLE;
    cfg.pull_down_en = GPIO_PULLDOWN_DISABLE;
    cfg.intr_type = intr_type;
    if (gpio_config(&cfg) != ESP_OK) return false;
    return gpio_isr_handler_add(pin, handler, arg) == ESP_OK;
}

} // namespace bnyfw::detail
