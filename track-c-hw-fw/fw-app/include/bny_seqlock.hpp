#pragma once
// Single-writer seqlock mailbox: one writer task publishes whole values, any
// number of readers copy a consistent snapshot without blocking the writer.
// Writer marks the version odd (fetch_add acq_rel), stores the value, then
// fetch_add(release) back to even. Readers load acquire, spin while odd, copy,
// fence (acquire), and re-load; commit only when the version is unchanged.
// Concurrent writers are NOT safe (parity would corrupt); exactly one caller
// task by design. The atomic version deletes copy/move: hold one instance.
#include <atomic>
#include <cstdint>

namespace bny {

template <typename T> class Seqlock {
   public:
    struct Snapshot {
        T value;
        uint32_t version = 0; // publish transaction: 0 = never published, then 2, 4, ...
    };

    void publish(const T& v) {
        version_.fetch_add(1, std::memory_order_acq_rel); // -> odd: write in progress
        value_ = v;
        version_.fetch_add(1, std::memory_order_release); // -> even: snapshot visible
    }

    [[nodiscard]] Snapshot load_snapshot() const {
        Snapshot s{};
        uint32_t version = 0;
        do {
            version = settled_version();
            s.value = value_;
            s.version = version;
            std::atomic_thread_fence(std::memory_order_acquire); // field loads stay before the recheck
        } while (version_.load(std::memory_order_acquire) != version);
        return s;
    }

    [[nodiscard]] T load() const {
        return load_snapshot().value;
    }

    // Current even version (spins out a mid-publish odd phase): 0 until first publish.
    [[nodiscard]] uint32_t version() const {
        return settled_version();
    }

   private:
    [[nodiscard]] uint32_t settled_version() const {
        uint32_t v = version_.load(std::memory_order_acquire);
        while (v & 1u)
            v = version_.load(std::memory_order_acquire);
        return v;
    }

    mutable std::atomic<uint32_t> version_{0}; // odd = write in progress
    T value_{};                                // writer: sole publish() caller only
};

} // namespace bny
