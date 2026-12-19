#pragma once
// Single-writer seqlock mailbox. One writer task publishes whole values;
// readers copy a consistent snapshot (version even and unchanged across the
// copy). Concurrent writers are NOT safe; exactly one caller task by design.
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
    // Odd version = a publish is in progress (bit 0 of the version counter).
    static constexpr uint32_t kWriteInProgressBit = 1u;

    [[nodiscard]] uint32_t settled_version() const {
        uint32_t version = version_.load(std::memory_order_acquire);
        while ((version & kWriteInProgressBit) != 0)
            version = version_.load(std::memory_order_acquire);
        return version;
    }

    mutable std::atomic<uint32_t> version_{0}; // odd = write in progress
    T value_{};                                // writer: sole publish() caller only
};

} // namespace bny
