cmake_minimum_required(VERSION 3.16)
# Generators run with the repo .venv when present (the face sprites need Pillow, which the IDF python env lacks).
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/../../.venv/bin/python3)
    set(BNY_GEN_PY ${CMAKE_CURRENT_LIST_DIR}/../../.venv/bin/python3)
else()
    set(BNY_GEN_PY python3)
endif()
# Generate bny_config_gen.hpp from config/*.json at configure time (a component CMakeLists cannot use
# add_custom_command during IDF's requirements scan).
execute_process(
    COMMAND ${BNY_GEN_PY} ${CMAKE_CURRENT_LIST_DIR}/../fw-app/gen_config.py
    RESULT_VARIABLE gen_rc)
if(NOT gen_rc EQUAL 0)
    message(FATAL_ERROR "gen_config.py failed (${gen_rc})")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
             ${CMAKE_CURRENT_LIST_DIR}/../../config/bunny.json
             ${CMAKE_CURRENT_LIST_DIR}/../../config/requirements.json)
# Same for the face sprites (bny_face_assets_gen.hpp).
execute_process(
    COMMAND ${BNY_GEN_PY} ${CMAKE_CURRENT_LIST_DIR}/../fw-app/gen_face_assets.py
    RESULT_VARIABLE gen_rc)
if(NOT gen_rc EQUAL 0)
    message(FATAL_ERROR "gen_face_assets.py failed (${gen_rc})")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
             ${CMAKE_CURRENT_LIST_DIR}/../fw-app/gen_face_assets.py
             ${CMAKE_CURRENT_LIST_DIR}/../fw-app/assets/face/sheet_wink.png
             ${CMAKE_CURRENT_LIST_DIR}/../fw-app/assets/face/sheet_happy.png
             ${CMAKE_CURRENT_LIST_DIR}/../fw-app/assets/face/sheet_sleep.png
             ${CMAKE_CURRENT_LIST_DIR}/../fw-app/assets/face/sheet_parts.png)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(bunny_fw)
