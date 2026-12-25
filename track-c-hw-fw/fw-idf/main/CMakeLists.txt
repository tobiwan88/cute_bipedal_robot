# fw-app/fw-common sources are compiled in by path (never copied); bny_config_gen.hpp comes from the top-level CMakeLists.
set(BNY_FW_DIR ${CMAKE_CURRENT_LIST_DIR}/../..)
set(BNY_WEIGHTS_DIR ${BNY_FW_DIR}/../track-b-sim/runs/bunny)

set(bny_srcs
    "app_main.cpp"
    "ble_task.cpp"
    "esp_buses.cpp"
    "board.cpp"
    "bus_task.cpp"
    "control_task.cpp"
    "diagnostics_task.cpp"
    "face_task.cpp"
    "imu_task.cpp"
    "ina_task.cpp"
    "shared_state.cpp"
    "weights.cpp"
    ${BNY_FW_DIR}/fw-app/src/bny_controller.cpp
    ${BNY_FW_DIR}/fw-app/src/bny_estimator.cpp
    ${BNY_FW_DIR}/fw-app/src/bny_face.cpp
    ${BNY_FW_DIR}/fw-app/src/bny_gait.cpp
    ${BNY_FW_DIR}/fw-app/src/bny_observation.cpp
    ${BNY_FW_DIR}/fw-common/src/bny_policy.cpp
    ${BNY_FW_DIR}/fw-common/src/bny_policy_pie.cpp)
if(CONFIG_BNY_BOOT_BENCH)
    list(APPEND bny_srcs "boot_bench.cpp" ${BNY_FW_DIR}/fw-common/src/bny_policy_reference.cpp)
endif()

idf_component_register(
    SRCS ${bny_srcs}
    INCLUDE_DIRS "." ${BNY_FW_DIR}/fw-app/include ${BNY_FW_DIR}/fw-common/include
    PRIV_REQUIRES esp_lcd driver bt nvs_flash heap esp_hw_support esp_driver_i2c esp_driver_ledc esp_driver_uart)

target_compile_options(${COMPONENT_LIB} PRIVATE -Wold-style-cast -Wshadow -Wno-error=old-style-cast)
# The PIE dot product in fw-common (bny_policy_pie.cpp) is compiled in only on cores that have the extension.
if(CONFIG_SOC_CPU_HAS_PIE)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE BNY_POLICY_HAS_PIE=1)
endif()
# Trained weights exist only after track-b-sim/export_esp32.py ran; weights.cpp is the only includer.
if(EXISTS ${BNY_WEIGHTS_DIR}/bny_policy_weights.hpp)
    target_include_directories(${COMPONENT_LIB} PRIVATE ${BNY_WEIGHTS_DIR})
    target_compile_definitions(${COMPONENT_LIB} PRIVATE BNY_HAS_WEIGHTS=1)
endif()
