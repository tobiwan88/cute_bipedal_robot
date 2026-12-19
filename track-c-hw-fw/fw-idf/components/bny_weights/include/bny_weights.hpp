#pragma once
// Accessors for the gitignored generated policy artifacts (R5): INT8 weights
// (track-b-sim/runs/bunny/bny_policy_weights.h) and the TFLM model
// (fw-idf/main/bny_model_tflm.h, a generated file that lives in main/ only as
// a path). This component's gen TUs are the ONLY TUs that include those
// headers; CMake selects gen vs stub TU per header by EXISTS, so consumers
// never test for header presence. nullptr = header absent at build time.
// Leaf component: no REQUIRES (fw-common include path only).
#include "bny_policy.h"
#include <cstddef>
#include <cstdint>

namespace bnyfw {

[[nodiscard]] const bny_policy_i8_t* bny_weights_i8(); // &BNY_POLICY_I8, or nullptr
[[nodiscard]] const float* bny_weights_q0();           // BNY_Q0_RAD[10], or nullptr
// TFLM model bytes; writes the length to *len when len != nullptr (0 when absent).
[[nodiscard]] const uint8_t* bny_weights_tflm(size_t* len);

} // namespace bnyfw
