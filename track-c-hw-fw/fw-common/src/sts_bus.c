#include "sts_bus.h"
#include <string.h>

#define REPLY_TIMEOUT_US 600u

uint8_t sts_checksum(const uint8_t* p, size_t n) {
    uint32_t s = 0;
    for (size_t i = 0; i < n; i++)
        s += p[i];
    return (uint8_t)(~s & 0xFF);
}

size_t sts_build(uint8_t id, uint8_t instr, const uint8_t* params, uint8_t np, uint8_t* out) {
    out[0] = 0xFF;
    out[1] = 0xFF;
    out[2] = id;
    out[3] = (uint8_t)(np + 2);
    out[4] = instr;
    if (np) memcpy(&out[5], params, np);
    out[5 + np] = sts_checksum(&out[2], 3u + np);
    return 6u + np;
}

/* read one status packet: FF FF ID LEN ERR PARAMS CHK */
static int read_status(const sts_hal_t* h, uint8_t expect_id, uint8_t* params, uint8_t np) {
    uint8_t b[6 + 32];
    if (np > 32) return -1;
    if (h->read(h->ctx, b, 5u + np + 1u, REPLY_TIMEOUT_US) != (int)(6 + np)) return -2;
    if (b[0] != 0xFF || b[1] != 0xFF || b[2] != expect_id || b[3] != np + 2) return -3;
    if (sts_checksum(&b[2], 3u + np) != b[5 + np]) return -4;
    if (b[4] != 0) return -(0x100 | b[4]); /* servo error bits (overload, overheat, voltage...) */
    if (np) memcpy(params, &b[5], np);
    return 0;
}

int sts_ping(const sts_hal_t* h, uint8_t id) {
    uint8_t p[8];
    size_t n = sts_build(id, STS_PING, NULL, 0, p);
    if (h->write(h->ctx, p, n) != (int)n) return -1;
    return read_status(h, id, NULL, 0);
}

int sts_write(const sts_hal_t* h, uint8_t id, uint8_t addr, const uint8_t* d, uint8_t n) {
    uint8_t prm[1 + 32], p[6 + 33];
    if (n > 32) return -1;
    prm[0] = addr;
    memcpy(&prm[1], d, n);
    size_t k = sts_build(id, STS_WRITE, prm, (uint8_t)(n + 1), p);
    if (h->write(h->ctx, p, k) != (int)k) return -1;
    return id == STS_BROADCAST ? 0 : read_status(h, id, NULL, 0);
}

int sts_read(const sts_hal_t* h, uint8_t id, uint8_t addr, uint8_t* d, uint8_t n) {
    uint8_t prm[2] = {addr, n}, p[8];
    size_t k = sts_build(id, STS_READ, prm, 2, p);
    if (h->write(h->ctx, p, k) != (int)k) return -1;
    return read_status(h, id, d, n);
}

int sts_sync_write_pos(const sts_hal_t* h, const uint8_t* ids, const int16_t* pos, uint8_t count) {
    uint8_t prm[2 + STS_MAX_IDS * 3], p[6 + sizeof prm];
    if (count > STS_MAX_IDS) return -1;
    prm[0] = STS_REG_GOAL_POS;
    prm[1] = 2;
    for (uint8_t i = 0; i < count; i++) {
        prm[2 + 3 * i] = ids[i];
        prm[3 + 3 * i] = (uint8_t)(pos[i] & 0xFF);
        prm[4 + 3 * i] = (uint8_t)((pos[i] >> 8) & 0xFF);
    }
    size_t k = sts_build(STS_BROADCAST, STS_SYNC_WRITE, prm, (uint8_t)(2 + 3 * count), p);
    return h->write(h->ctx, p, k) == (int)k ? 0 : -1;
}

static int16_t sm16(uint16_t v, int signbit) { /* STS sign-magnitude -> int16 */
    uint16_t mag = v & (uint16_t)((1u << signbit) - 1u);
    return (v & (1u << signbit)) ? -(int16_t)mag : (int16_t)mag;
}

int sts_sync_read_state(const sts_hal_t* h, const uint8_t* ids, uint8_t count, sts_state_t* out) {
    uint8_t prm[2 + STS_MAX_IDS], p[6 + sizeof prm];
    if (count > STS_MAX_IDS) return -1;
    prm[0] = STS_REG_PRESENT_POS;
    prm[1] = 6;
    memcpy(&prm[2], ids, count);
    size_t k = sts_build(STS_BROADCAST, STS_SYNC_READ, prm, (uint8_t)(2 + count), p);
    if (h->write(h->ctx, p, k) != (int)k) return -1;
    /* Read every reply in one go, then match packets by ID. A silent servo only costs its own slot and
       does not desynchronise the ones after it. */
    uint8_t b[STS_MAX_IDS * 12];
    int got = h->read(h->ctx, b, (size_t)count * 12u, REPLY_TIMEOUT_US * count);
    for (uint8_t i = 0; i < count; i++)
        out[i].ok = false;
    int good = 0;
    for (int j = 0; got > 0 && j + 12 <= got;) {
        if (b[j] != 0xFF || b[j + 1] != 0xFF || b[j + 3] != 8) {
            j++;
            continue;
        }
        const uint8_t* q = &b[j];
        if (sts_checksum(&q[2], 9) != q[11] || q[4] != 0) {
            j += 12;
            continue;
        }
        for (uint8_t i = 0; i < count; i++) {
            if (ids[i] != q[2] || out[i].ok) continue;
            const uint8_t* d = &q[5];
            out[i].pos = (int16_t)(d[0] | (d[1] << 8));
            out[i].speed = sm16((uint16_t)(d[2] | (d[3] << 8)), 15);
            out[i].load = sm16((uint16_t)(d[4] | (d[5] << 8)), 10);
            out[i].ok = true;
            good++;
        }
        j += 12;
    }
    return good;
}

int sts_set_return_delay_zero(const sts_hal_t* h, uint8_t id) {
    uint8_t zero = 0, one = 1;
    int r = sts_write(h, id, STS_REG_LOCK, &zero, 1);
    if (r) return r;
    r = sts_write(h, id, STS_REG_RETURN_DELAY, &zero, 1);
    int r2 = sts_write(h, id, STS_REG_LOCK, &one, 1);
    return r ? r : r2;
}
