#pragma once
// Latest-value mailbox for small values shared between tasks. A mutex (priority inheritance on target) keeps a
// higher-priority reader from spinning against a preempted writer.
#include <cstdint>
#include <mutex>

namespace bny {

template <typename T> class Mailbox {
   public:
    struct Snapshot {
        T value{};
        uint32_t version = 0; // number of publishes; 0 = never published
    };

    void publish(const T& value) {
        const std::lock_guard<std::mutex> guard(mutex_);
        snapshot_.value = value;
        ++snapshot_.version;
    }

    [[nodiscard]] Snapshot load_snapshot() const {
        const std::lock_guard<std::mutex> guard(mutex_);
        return snapshot_;
    }

    [[nodiscard]] T load() const {
        return load_snapshot().value;
    }

   private:
    mutable std::mutex mutex_;
    Snapshot snapshot_;
};

} // namespace bny
