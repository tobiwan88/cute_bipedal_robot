#include "bny_link.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void feed(bny_link_rx_t* rx, const uint8_t* f, size_t n, int* got) {
    for (size_t i = 0; i < n; i++)
        if (bny_link_rx_feed(rx, f[i])) (*got)++;
}

int main(void) {
    /* CRC-16/CCITT-FALSE check value */
    assert(bny_crc16((const uint8_t*)"123456789", 9) == 0x29B1);

    /* COBS round trips incl. zeros and long runs */
    uint8_t in[300], enc[310], dec[310];
    srand(1);
    for (int t = 0; t < 2000; t++) {
        size_t n = (size_t)(rand() % 300);
        for (size_t i = 0; i < n; i++)
            in[i] = (rand() % 4 == 0) ? 0 : (uint8_t)rand();
        size_t k = bny_cobs_encode(in, n, enc);
        for (size_t i = 0; i < k; i++)
            assert(enc[i] != 0);
        size_t m = bny_cobs_decode(enc, k, dec);
        assert(m == n && memcmp(in, dec, n) == 0);
    }

    /* CmdPacket and TelemPacket frames */
    bny_cmd_t c = {.vx_mm_s = 150, .vy_mm_s = -20, .yaw_mrad_s = 300, .mode = BNY_MODE_WALK, .ear_deg = {20, -20}};
    bny_telem_t tl = {.pitch_cdeg = -125, .battery_mv = 11870, .current_ma = 3200, .uptime_ms = 123456};
    uint8_t f1[BNY_LINK_MAX_FRAME], f2[BNY_LINK_MAX_FRAME];
    size_t n1 = bny_link_encode(BNY_PKT_CMD, 7, &c, sizeof c, f1);
    size_t n2 = bny_link_encode(BNY_PKT_TELEM, 8, &tl, sizeof tl, f2);
    printf("cmd frame %zu bytes, telem frame %zu bytes -> %.0f us + %.0f us per 50 Hz cycle at 2 Mbps\n",
           n1,
           n2,
           n1 * 10 / 2.0,
           n2 * 10 / 2.0);

    bny_link_rx_t rx;
    bny_link_rx_init(&rx);
    int got = 0;
    uint8_t junk[] = {0x12, 0x34, 0x00}; /* garbage before first frame must be rejected */
    feed(&rx, junk, sizeof junk, &got);
    assert(got == 0);
    feed(&rx, f1, n1, &got);
    assert(got == 1 && rx.type == BNY_PKT_CMD && rx.seq == 7 && rx.len == 16);
    bny_cmd_t c2;
    memcpy(&c2, rx.payload, sizeof c2);
    assert(c2.vx_mm_s == 150 && c2.ear_deg[1] == -20);
    f2[3] ^= 0x40; /* corrupt telemetry -> CRC or framing error, no packet */
    uint32_t errs = rx.crc_errors + rx.frame_errors;
    feed(&rx, f2, n2, &got);
    assert(got == 1 && rx.crc_errors + rx.frame_errors == errs + 1);

    assert(!bny_cmd_watchdog_expired(1000, 1199));
    assert(bny_cmd_watchdog_expired(1000, 1201));
    assert(!bny_cmd_watchdog_expired(0xFFFFFFA0u, 0x00000010u)); /* wraps safely */
    printf("test_link: all passed\n");
    return 0;
}
