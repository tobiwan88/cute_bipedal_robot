#pragma once

namespace bnyfw {

// Base for objects that tasks, ISRs or drivers hold by address: never copied or moved.
struct Immovable {
    Immovable() = default;
    Immovable(const Immovable&) = delete;
    Immovable(Immovable&&) = delete;
    Immovable& operator=(const Immovable&) = delete;
    Immovable& operator=(Immovable&&) = delete;
};

} // namespace bnyfw
