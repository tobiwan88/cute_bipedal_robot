cmake_minimum_required(VERSION 3.24)
project(bny_fw_common LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Drivers (lsm6dsv16x, ina226, sts_bus) are header-only templates over the bus concepts in bny_bus.hpp.
add_library(bny_common
    src/bny_policy.cpp
    src/bny_policy_reference.cpp
    src/bny_policy_pie.cpp)
target_include_directories(bny_common PUBLIC include)
if(NOT MSVC)
    target_compile_options(bny_common PRIVATE -Wall -Wextra -Wold-style-cast -Wshadow -Wconversion -Wno-sign-conversion -Werror)
endif()

include(CTest)
if(BUILD_TESTING)
    foreach(test_name IN ITEMS sts policy imu ina226)
        add_executable(test_${test_name} test/test_${test_name}.cpp)
        target_link_libraries(test_${test_name} PRIVATE bny_common)
        if(NOT MSVC)
            # -UNDEBUG keeps assert() checks live in Release builds (tests are assert-based)
            target_compile_options(test_${test_name} PRIVATE -Wall -Wextra -Wold-style-cast -Wshadow -Wconversion -Wno-sign-conversion -Werror -UNDEBUG)
        endif()
        add_test(NAME ${test_name} COMMAND test_${test_name})
    endforeach()
    target_link_libraries(test_policy PRIVATE m)
endif()
