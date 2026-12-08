#pragma once

#include <cstdint>

namespace pgl { namespace gld {

class Gld4HotspotMode {
public:
    enum class Change : uint8_t { None, EnterDataset, EnterRunning };
    static constexpr uint32_t DISCONNECT_GRACE_MS = 20000;

    bool dataset() const { return dataset_; }
    Change update(uint32_t now, bool eligible, uint8_t stations, bool atCycleBoundary) {
        if (!eligible) {
            disconnected_ = false;
            if (!dataset_) return Change::None;
            dataset_ = false;
            return Change::EnterRunning;
        }
        if (stations != 0) {
            disconnected_ = false;
            if (!dataset_ && atCycleBoundary) {
                dataset_ = true;
                return Change::EnterDataset;
            }
        } else if (dataset_) {
            if (!disconnected_) {
                disconnected_ = true;
                disconnectedAt_ = now;
            } else if (now - disconnectedAt_ >= DISCONNECT_GRACE_MS) {
                disconnected_ = false;
                dataset_ = false;
                return Change::EnterRunning;
            }
        }
        return Change::None;
    }

private:
    bool dataset_ = false;
    bool disconnected_ = false;
    uint32_t disconnectedAt_ = 0;
};

}}  // namespace pgl::gld
