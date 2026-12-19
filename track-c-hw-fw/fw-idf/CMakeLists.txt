cmake_minimum_required(VERSION 3.16)
# Generate bny_config_gen.hpp from config/*.json at configure time (component
# CMakeLists cannot use add_custom_command during IDF's requirements scan).
execute_process(
    COMMAND python3 ${CMAKE_CURRENT_LIST_DIR}/../fw-app/gen_config.py
    RESULT_VARIABLE gen_rc)
if(NOT gen_rc EQUAL 0)
    message(FATAL_ERROR "gen_config.py failed (${gen_rc})")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
             ${CMAKE_CURRENT_LIST_DIR}/../config/bunny.json
             ${CMAKE_CURRENT_LIST_DIR}/../config/requirements.json)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(bunny_fw)
