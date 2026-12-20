// Bus test against simulated STS3215 servos behind a fake UartBus that, like the mainboard RX buffer,
// echoes every transmitted byte before the servo replies (PING/READ/WRITE/SYNC_READ, stores SYNC_WRITE).
#include "bny_bus.hpp"
#include "sts_bus.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <span>

using namespace bny;

struct FakeUartBus {
    std::array<std::array<std::uint8_t, 0x50>, 256> mem{};
    std::array<std::byte, 512> rxq{};
    std::size_t rxn = 0;
    std::size_t rxr = 0;
    std::size_t bytes_on_bus = 0;
    bool echo = true;
    bool corrupt_echo = false;
    std::uint8_t silent_id = 4;  // SYNC_READ never answers for this id
    std::uint64_t waited_us = 0; // time a real bus would spend in read() waiting for bytes that never come

    void reply(std::uint8_t id, const std::uint8_t* data, std::uint8_t n) {
        std::array<std::byte, 40> p{};
        p[0] = std::byte{0xFF};
        p[1] = std::byte{0xFF};
        p[2] = static_cast<std::byte>(id);
        p[3] = static_cast<std::byte>(n + 2);
        p[4] = std::byte{0};
        for (std::uint8_t i = 0; i < n; ++i)
            p[5 + i] = static_cast<std::byte>(data[i]);
        p[5 + n] = static_cast<std::byte>(sts_checksum(std::span<const std::byte>(p.data() + 2, 3u + n)));
        std::copy(p.begin(), p.begin() + 6u + n, rxq.begin() + static_cast<std::ptrdiff_t>(rxn));
        rxn += 6u + n;
        bytes_on_bus += 6u + n;
    }

    BusResult<void> write(std::span<const std::byte> pkt) {
        bytes_on_bus += pkt.size();
        if (echo) {
            std::copy(pkt.begin(), pkt.end(), rxq.begin() + static_cast<std::ptrdiff_t>(rxn));
            if (corrupt_echo) rxq[rxn + 2] ^= std::byte{0x01};
            rxn += pkt.size();
        }
        assert(pkt.size() >= 6 && pkt[0] == std::byte{0xFF} && pkt[1] == std::byte{0xFF});
        assert(sts_checksum(pkt.subspan(2, pkt.size() - 3)) == std::to_integer<std::uint8_t>(pkt[pkt.size() - 1]));
        const std::uint8_t id = std::to_integer<std::uint8_t>(pkt[2]);
        const auto instr = static_cast<StsInstr>(std::to_integer<std::uint8_t>(pkt[4]));
        const std::uint8_t* prm = reinterpret_cast<const std::uint8_t*>(pkt.data() + 5);
        const std::uint8_t np = static_cast<std::uint8_t>(std::to_integer<std::uint8_t>(pkt[3]) - 2);
        switch (instr) {
        case StsInstr::Ping:
            if (mem[id][static_cast<std::size_t>(StsReg::Id)] == id) reply(id, nullptr, 0);
            break;
        case StsInstr::Read:
            reply(id, &mem[id][prm[0]], prm[1]);
            break;
        case StsInstr::Write:
            if (prm[0] < 0x28 && mem[id][static_cast<std::size_t>(StsReg::Lock)] != 0) break; // EEPROM locked
            std::memcpy(mem[id].data() + prm[0], &prm[1], np - 1u);
            if (id != ServoId::broadcast_id().value) reply(id, nullptr, 0);
            break;
        case StsInstr::SyncWrite: {
            const std::uint8_t addr = prm[0], len = prm[1];
            for (std::uint8_t i = 2; i + len < np + 1; i = static_cast<std::uint8_t>(i + len + 1)) {
                std::memcpy(mem[prm[i]].data() + addr, &prm[i + 1], len);
            }
            break;
        }
        case StsInstr::SyncRead:
            for (std::uint8_t i = 2; i < np; i++) {
                if (mem[prm[i]][static_cast<std::size_t>(StsReg::Id)] == prm[i] && prm[i] != silent_id) {
                    reply(prm[i], &mem[prm[i]][prm[0]], prm[1]);
                }
            }
            break;
        default:
            break;
        }
        return {};
    }

    void discard_input() {
        rxr = rxn = 0;
    }

    BusResult<std::size_t> read(std::span<std::byte> data, Microseconds timeout) {
        const std::size_t k = std::min(rxn - rxr, data.size());
        if (k < data.size()) waited_us += timeout.value;
        std::copy_n(rxq.begin() + static_cast<std::ptrdiff_t>(rxr), k, data.begin());
        rxr += k;
        if (rxr == rxn) rxr = rxn = 0;
        return k;
    }
};

int main() {
    FakeUartBus bus;
    StsBus sts(bus);

    std::array<std::byte, 6> ping{};
    const std::size_t ping_len = sts_build_packet(ServoId{1}, StsInstr::Ping, {}, ping);
    const std::array<std::byte, 6> ref{std::byte{0xFF},
                                       std::byte{0xFF},
                                       std::byte{0x01},
                                       std::byte{0x02},
                                       std::byte{0x01},
                                       std::byte{0xFB}}; // Feetech manual example
    assert(ping_len == 6 && ping == ref);

    const std::array<ServoId, 5> ids{ServoId{1}, ServoId{2}, ServoId{3}, ServoId{4}, ServoId{5}};
    for (const ServoId id : ids) {
        bus.mem[id.value][static_cast<std::size_t>(StsReg::Id)] = id.value;
        bus.mem[id.value][static_cast<std::size_t>(StsReg::Lock)] = 1;
        bus.mem[id.value][static_cast<std::size_t>(StsReg::ReturnDelay)] = 250;
    }
    for (const ServoId id : ids)
        assert(sts.ping(id));
    auto absent = sts.ping(ServoId{9});
    assert(!absent && absent.error().kind == BusError::ShortTransfer); // echo arrives, the servo stays silent

    { // the echo of a ping (FF FF 01 02 01 FB) must never be parsed as a servo reply
        FakeUartBus silent;
        StsBus silent_sts(silent);
        auto lost = silent_sts.ping(ServoId{1});
        assert(!lost && lost.error().kind == BusError::ShortTransfer); // no reply bytes left after the echo
        silent.corrupt_echo = true;
        auto garbled = silent_sts.ping(ServoId{1});
        assert(!garbled && garbled.error().kind == BusError::BadEcho); // bus collision / wiring fault
        FakeUartBus dead;
        dead.echo = false;
        StsBus dead_sts(dead);
        auto none = dead_sts.ping(ServoId{1});
        assert(!none && none.error().kind == BusError::ShortTransfer); // unpowered or disconnected bus
    }

    assert(sts.set_return_delay_zero(ServoId{2}));
    std::array<std::byte, 1> rd{std::byte{99}};
    assert(sts.read_register(ServoId{2}, StsReg::ReturnDelay, rd));
    assert(rd[0] == std::byte{0});
    std::array<std::byte, 1> lk{};
    assert(sts.read_register(ServoId{2}, StsReg::Lock, lk));
    assert(lk[0] == std::byte{1}); // relocked

    std::array<ServoTicks, 5> goal{};
    for (std::size_t i = 0; i < 5; i++)
        goal[i] = radians_to_ticks(Radians{-0.26f + 0.1f * static_cast<float>(i)});
    bus.bytes_on_bus = 0;
    assert(sts.sync_write_positions(ids, goal));
    for (std::size_t i = 0; i < 5; i++) { // servo "moves": copy goal into present, add speed/load
        const std::uint8_t id = ids[i].value;
        std::memcpy(&bus.mem[id][static_cast<std::size_t>(StsReg::PresentPos)],
                    &bus.mem[id][static_cast<std::size_t>(StsReg::GoalPos)],
                    2);
        const std::uint16_t spd = 0x8000u | 120u, load = 0x400u | 55u; // -120 ticks/s, -5.5 %
        bus.mem[id][static_cast<std::size_t>(StsReg::PresentSpeed)] = static_cast<std::uint8_t>(spd & 0xFFu);
        bus.mem[id][static_cast<std::size_t>(StsReg::PresentSpeed) + 1] = static_cast<std::uint8_t>(spd >> 8u);
        bus.mem[id][static_cast<std::size_t>(StsReg::PresentLoad)] = static_cast<std::uint8_t>(load & 0xFFu);
        bus.mem[id][static_cast<std::size_t>(StsReg::PresentLoad) + 1] = static_cast<std::uint8_t>(load >> 8u);
    }
    bus.waited_us = 0;
    auto states = sts.sync_read_state(ids);
    assert(bus.waited_us == kStsReplyTimeout.value * ids.size()); // the silent servo costs the full window
    assert(states && states->count == 5 && states->answered == 4 && !states->servos[3].answered);
    for (std::size_t i = 0; i < 5; i++) {
        if (states->servos[i].answered) {
            assert(states->servos[i].position == goal[i]);
            assert(states->servos[i].speed == TicksPerSecond{-120});
            assert(states->servos[i].load == LoadTenthsPercent{-55});
        }
    }
    std::printf(
        "one leg cycle: %zu bytes on the bus (4 of 5 replied); budget %u us for 5 servos at 1 Mbps (cycle 4000 us "
        "at 250 Hz)\n",
        bus.bytes_on_bus,
        static_cast<unsigned>(sts_cycle_time(5).value));
    assert(sts_cycle_time(5).value == 1060u);
    assert(sts_cycle_time(5).value < 4000u);
    { // a complete sync read returns as soon as every reply is in; stale bytes never poison the next request
        bus.silent_id = 0;
        bus.waited_us = 0;
        auto full = sts.sync_read_state(ids);
        assert(full && full->answered == 5 && bus.waited_us == 0);
        bus.reply(1, nullptr, 0);
        assert(sts.ping(ServoId{2}));
    }
    const float back = ticks_to_radians(radians_to_ticks(Radians{0.5236f})).value;
    assert(back > 0.520f && back < 0.527f);
    std::printf("test_sts: all passed\n");
    return 0;
}
