cmake_minimum_required(VERSION 3.24)
project(bny_fw_app LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Generated headers land in include/ (gitignored), as the old Makefile rules did.
# gen_face_assets.py needs Pillow: prefer the repo .venv, else python3.
if(EXISTS ${CMAKE_CURRENT_SOURCE_DIR}/../../.venv/bin/python3)
    set(BNY_PYTHON ${CMAKE_CURRENT_SOURCE_DIR}/../../.venv/bin/python3)
else()
    find_program(BNY_PYTHON NAMES python3 REQUIRED)
endif()

add_custom_command(
    OUTPUT ${CMAKE_CURRENT_SOURCE_DIR}/include/bny_config_gen.hpp
    COMMAND ${BNY_PYTHON} gen_config.py
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    DEPENDS gen_config.py ../../config/bunny.json ../../config/requirements.json
    COMMENT "Generating bny_config_gen.hpp from config/*.json")
add_custom_command(
    OUTPUT ${CMAKE_CURRENT_SOURCE_DIR}/include/bny_face_assets_gen.hpp
    COMMAND ${BNY_PYTHON} gen_face_assets.py
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    DEPENDS gen_face_assets.py
            assets/face/sheet_wink.png
            assets/face/sheet_happy.png
            assets/face/sheet_sleep.png
            assets/face/sheet_parts.png
    COMMENT "Generating bny_face_assets_gen.hpp from assets/face sheets")

add_library(bny_app
    src/bny_cmd.cpp
    src/bny_estimator.cpp
    src/bny_face.cpp
    src/bny_obs.cpp
    src/bny_policy_iface.cpp
    ../fw-common/src/bny_link.cpp
    ../fw-common/src/bny_policy.cpp
    ../fw-common/src/bny_policy_pie.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/include/bny_config_gen.hpp
    ${CMAKE_CURRENT_SOURCE_DIR}/include/bny_face_assets_gen.hpp)
target_include_directories(bny_app PUBLIC include ../fw-common/include)
target_link_libraries(bny_app PUBLIC m)
if(NOT MSVC)
    target_compile_options(bny_app PRIVATE -Wall -Wextra -Werror)
endif()

include(CTest)
if(BUILD_TESTING)
    foreach(test_name IN ITEMS test_app test_estimator bench)
        add_executable(${test_name} test/${test_name}.cpp)
        target_link_libraries(${test_name} PRIVATE bny_app)
        if(NOT MSVC)
            target_compile_options(${test_name} PRIVATE -Wall -Wextra -Werror -UNDEBUG)
        endif()
        add_test(NAME ${test_name} COMMAND ${test_name})
    endforeach()
    # test_app writes its PPM sheet to build/faces.ppm relative to the source tree.
    set_tests_properties(test_app PROPERTIES WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR})
endif()
