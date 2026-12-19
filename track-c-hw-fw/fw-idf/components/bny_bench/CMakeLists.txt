# Policy bench component (R5): the real bench_task.cpp is compiled only when
# a generated weights/model header exists at configure time (the same EXISTS
# checks bny_weights uses); otherwise bench_stub.cpp provides the same
# bny_bench_start() API as a one-line no-op. Dependency direction: bny_bench
# -> bny_weights (generated-array accessors) and -> main: the fw-app policy
# backends bench calls (make_i8/make_i8_pie/make_tflm) are compiled into the
# main component, and bench needs pins.hpp from there too. main REQUIRES this
# component for bny_bench_start(), so the edge is a deliberate, IDF-supported
# cycle (include dirs + link libs resolve iteratively); there is no path from
# the bench back into main's service code beyond those backend symbols.
set(BNY_FW_DIR ${CMAKE_CURRENT_LIST_DIR}/../../..)
set(BNY_RUNS_DIR ${BNY_FW_DIR}/../track-b-sim/runs/bunny)
set(BNY_MAIN_DIR ${CMAKE_CURRENT_LIST_DIR}/../../main)

if(EXISTS ${BNY_RUNS_DIR}/bny_policy_weights.h OR EXISTS ${BNY_MAIN_DIR}/bny_model_tflm.h)
    set(BNY_BENCH_SRC src/bench_task.cpp)
    set(BNY_BENCH_ON 1)
else()
    set(BNY_BENCH_SRC src/bench_stub.cpp)
    set(BNY_BENCH_ON 0)
endif()
message(STATUS "bny_bench: enabled=${BNY_BENCH_ON} (${BNY_BENCH_SRC})")

idf_component_register(
    SRCS ${BNY_BENCH_SRC}
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS ${BNY_MAIN_DIR} ${BNY_FW_DIR}/fw-app/include ${BNY_FW_DIR}/fw-common/include
    PRIV_REQUIRES bny_weights heap esp_hw_support esp_timer esp_driver_gpio main)
# BNY_HAS_TFLM exposes the TFLM backend declarations in bny_policy_iface.hpp
# (same define main passes for its fw-app TUs; the impl lives there). The
# bench reaches it only behind a runtime bny_weights_tflm() != nullptr guard.
target_compile_definitions(${COMPONENT_LIB} PRIVATE BNY_HAS_TFLM=1)
