cmake_minimum_required(VERSION 3.24)
project(bny_fw_app LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Generated headers land in include/ (gitignored). gen_face_assets.py needs Pillow: prefer the repo .venv.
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
    DEPENDS gen_face_assets.py ../../config/bunny.json
            assets/face/sheet_wink.png
            assets/face/sheet_happy.png
            assets/face/sheet_sleep.png
            assets/face/sheet_parts.png
    COMMENT "Generating bny_face_assets_gen.hpp from assets/face sheets")

add_library(bny_app
    src/bny_controller.cpp
    src/bny_estimator.cpp
    src/bny_face.cpp
    src/bny_gait.cpp
    src/bny_observation.cpp
    ../fw-common/src/bny_policy.cpp
    ../fw-common/src/bny_policy_reference.cpp
    ../fw-common/src/bny_policy_pie.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/include/bny_config_gen.hpp
    ${CMAKE_CURRENT_SOURCE_DIR}/include/bny_face_assets_gen.hpp)
target_include_directories(bny_app PUBLIC include ../fw-common/include)
target_link_libraries(bny_app PUBLIC m)
if(NOT MSVC)
    target_compile_options(bny_app PRIVATE -Wall -Wextra -Wold-style-cast -Wshadow -Wconversion -Wno-sign-conversion -Werror)
endif()

include(CTest)
if(BUILD_TESTING)
    find_package(Threads REQUIRED)
    foreach(test_name IN ITEMS test_app test_estimator test_controller test_timing)
        add_executable(${test_name} test/${test_name}.cpp)
        target_link_libraries(${test_name} PRIVATE bny_app Threads::Threads)
        if(NOT MSVC)
            target_compile_options(${test_name} PRIVATE -Wall -Wextra -Wold-style-cast -Wshadow -Wconversion -Wno-sign-conversion -Werror -UNDEBUG)
        endif()
        add_test(NAME ${test_name} COMMAND ${test_name})
    endforeach()
    # Sim -> firmware contract: needs mujoco in the repo .venv (track-b-sim rolls out the observations); skipped without.
    execute_process(COMMAND ${BNY_PYTHON} -c "import mujoco" RESULT_VARIABLE BNY_NO_MUJOCO OUTPUT_QUIET ERROR_QUIET)
    if(BNY_NO_MUJOCO)
        add_test(NAME test_contract COMMAND ${CMAKE_COMMAND} -E echo "test_contract SKIPPED: mujoco not importable by ${BNY_PYTHON}")
        set_tests_properties(test_contract PROPERTIES SKIP_REGULAR_EXPRESSION "SKIPPED")
    else()
        set(BNY_SIM_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../track-b-sim)
        add_custom_command(
            OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/contract_gen.h
            COMMAND ${BNY_PYTHON} export_contract.py ${CMAKE_CURRENT_BINARY_DIR}/contract_gen.h
            WORKING_DIRECTORY ${BNY_SIM_DIR}
            DEPENDS ${BNY_SIM_DIR}/export_contract.py ${BNY_SIM_DIR}/bunny_env.py ${BNY_SIM_DIR}/walk_gen.py
                    ${BNY_SIM_DIR}/gen_mjcf.py ../../config/bunny.json
            COMMENT "Rolling out the sim for the firmware contract test")
        add_executable(test_contract test/test_contract.cpp ${CMAKE_CURRENT_BINARY_DIR}/contract_gen.h)
        target_include_directories(test_contract PRIVATE ${CMAKE_CURRENT_BINARY_DIR})
        target_link_libraries(test_contract PRIVATE bny_app)
        if(NOT MSVC)
            target_compile_options(test_contract PRIVATE -Wall -Wextra -Wold-style-cast -Wshadow -Wconversion -Wno-sign-conversion -Werror)
        endif()
        add_test(NAME test_contract COMMAND test_contract)
    endif()
    # test_app writes its PPM sheet to build/faces.ppm relative to the source tree.
    set_tests_properties(test_app PROPERTIES WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR})
endif()
