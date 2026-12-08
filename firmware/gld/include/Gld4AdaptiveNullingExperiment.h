#pragma once

#include <cmath>
#include <cstdint>

namespace pgl::gld {

// Laboratory-only decision; equality at the limits is accepted. The delayed
// reference must be measured at the same DAC code after at least 150 ms.
inline bool gld4TrialReferenceAccept(bool valid, bool stable, float fastV,
                                     float referenceV, float baselineV,
                                     float minFinalV, float riseThresholdV,
                                     float toleranceV) {
    return valid && stable && std::isfinite(fastV) && std::isfinite(referenceV) &&
        std::isfinite(baselineV) && std::isfinite(minFinalV) &&
        std::isfinite(riseThresholdV) && std::isfinite(toleranceV) &&
        toleranceV >= 0.0f && riseThresholdV >= 0.0f &&
        std::fabs(referenceV - fastV) <= toleranceV &&
        referenceV >= minFinalV && referenceV - baselineV >= riseThresholdV;
}

}  // namespace pgl::gld
