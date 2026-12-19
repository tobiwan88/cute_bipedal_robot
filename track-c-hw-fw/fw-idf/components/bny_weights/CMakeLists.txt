# Generated-artifact accessors (R5): the only component whose TUs include the
# gitignored generated headers. Per header, CMake picks the gen TU (direct
# unconditional include) when the header EXISTS at configure time, else a stub
# TU returning nullptr. Build-system EXISTS only; no __has_include anywhere.
set(BNY_FW_DIR ${CMAKE_CURRENT_LIST_DIR}/../../..)
set(BNY_RUNS_DIR ${BNY_FW_DIR}/../track-b-sim/runs/bunny)
set(BNY_MAIN_DIR ${CMAKE_CURRENT_LIST_DIR}/../../main)

if(EXISTS ${BNY_RUNS_DIR}/bny_policy_weights.h)
    set(bny_weights_i8_src src/bny_weights_i8_gen.cpp)
    set(BNY_WEIGHTS_I8 1)
else()
    set(bny_weights_i8_src src/bny_weights_i8_stub.cpp)
    set(BNY_WEIGHTS_I8 0)
endif()
if(EXISTS ${BNY_MAIN_DIR}/bny_model_tflm.h)
    set(bny_weights_tflm_src src/bny_weights_tflm_gen.cpp)
    set(BNY_WEIGHTS_TFLM 1)
else()
    set(bny_weights_tflm_src src/bny_weights_tflm_stub.cpp)
    set(BNY_WEIGHTS_TFLM 0)
endif()
message(STATUS "bny_weights: I8=${BNY_WEIGHTS_I8} TFLM=${BNY_WEIGHTS_TFLM}")

idf_component_register(
    SRCS ${bny_weights_i8_src} ${bny_weights_tflm_src}
    INCLUDE_DIRS "include" ${BNY_FW_DIR}/fw-common/include
    PRIV_INCLUDE_DIRS ${BNY_RUNS_DIR} ${BNY_MAIN_DIR})
