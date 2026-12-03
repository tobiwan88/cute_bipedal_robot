# Zio shield pin map (v1.3) — fill the STM32 port column from UM3417 / CubeMX before layout

| Function | Arduino/Zio signal | STM32N657 port | Peripheral | Status |
| :--- | :--- | :--- | :--- | :--- |
| IMU SCK / MISO / MOSI / CS | D13 / D12 / D11 / D10 | ? | SPI (Arduino SPI) | verify |
| IMU INT1 | D9 | ? | EXTI | verify |
| INA226 SCL / SDA | D15 / D14 | ? | I2C (Arduino I2C) | verify |
| Left bus TX / RX | USART_A (not D0/D1 if they go to ST-LINK VCP) | ? | USART, DMA | **decide** |
| Left bus DIR | D2 | ? | GPIO | verify |
| Right bus TX / RX | USART_B (Zio UART2 on CN9) | ? | USART, DMA | verify |
| Right bus DIR | D3 | ? | GPIO | verify |
| ESP32 link TX / RX | USART_C (Zio UART3 on CN10) | ? | USART 2 Mbps, DMA | verify |
| Ear PWM L / R | D5 / D6 | ? | TIM PWM | verify |
| 5 V in | E5V on CN8 | — | power jumper to E5V | **verify** |

Checks before Gerbers:
1. USART_A/B/C each have a free DMA stream and support 1 Mbps / 2 Mbps from their kernel clock.
2. No Zio pin used here is shared with the camera FPC, Ethernet RMII or the boot pins.
3. Pins receiving bus RX are behind the 10 k / 20 k dividers (5 V never reaches the MCU).
