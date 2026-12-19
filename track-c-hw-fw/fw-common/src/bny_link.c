#include "bny_link.h"
#include <string.h>

uint16_t bny_crc16(const uint8_t* d, size_t n) { /* CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF */
    uint16_t c = 0xFFFF;
    while (n--) {
        c ^= (uint16_t)(*d++) << 8;
        for (int i = 0; i < 8; i++)
            c = (c & 0x8000) ? (uint16_t)((c << 1) ^ 0x1021) : (uint16_t)(c << 1);
    }
    return c;
}

size_t bny_cobs_encode(const uint8_t* in, size_t n, uint8_t* out) {
    size_t r = 0, w = 1, code_i = 0;
    uint8_t code = 1;
    while (r < n) {
        if (in[r] == 0) {
            out[code_i] = code;
            code = 1;
            code_i = w++;
        } else {
            out[w++] = in[r];
            code++;
            if (code == 0xFF) {
                out[code_i] = code;
                code = 1;
                code_i = w++;
            }
        }
        r++;
    }
    out[code_i] = code;
    return w;
}

size_t bny_cobs_decode(const uint8_t* in, size_t n, uint8_t* out) {
    size_t r = 0, w = 0;
    while (r < n) {
        uint8_t code = in[r];
        if (code == 0 || r + code > n) return 0;
        r++;
        for (uint8_t i = 1; i < code; i++) {
            if (in[r] == 0) return 0;
            out[w++] = in[r++];
        }
        if (code != 0xFF && r < n) out[w++] = 0;
    }
    return w;
}

size_t bny_link_encode(uint8_t type, uint8_t seq, const void* payload, size_t len, uint8_t* out) {
    uint8_t raw[BNY_LINK_MAX_PAYLOAD + 4];
    if (len > BNY_LINK_MAX_PAYLOAD) return 0;
    raw[0] = type;
    raw[1] = seq;
    memcpy(&raw[2], payload, len);
    uint16_t c = bny_crc16(raw, len + 2);
    raw[len + 2] = (uint8_t)(c & 0xFF);
    raw[len + 3] = (uint8_t)(c >> 8);
    size_t k = bny_cobs_encode(raw, len + 4, out);
    out[k++] = 0x00;
    return k;
}

void bny_link_rx_init(bny_link_rx_t* rx) {
    memset(rx, 0, sizeof *rx);
}

bool bny_link_rx_feed(bny_link_rx_t* rx, uint8_t b) {
    if (b != 0x00) {
        if (rx->n < sizeof rx->buf)
            rx->buf[rx->n++] = b;
        else {
            rx->n = 0;
            rx->frame_errors++;
        }
        return false;
    }
    uint8_t raw[BNY_LINK_MAX_FRAME];
    size_t n = rx->n;
    rx->n = 0;
    if (n == 0) return false;
    size_t k = bny_cobs_decode(rx->buf, n, raw);
    if (k < 4 || k - 4 > BNY_LINK_MAX_PAYLOAD) {
        rx->frame_errors++;
        return false;
    }
    uint16_t c = (uint16_t)(raw[k - 2] | (raw[k - 1] << 8));
    if (bny_crc16(raw, k - 2) != c) {
        rx->crc_errors++;
        return false;
    }
    rx->type = raw[0];
    rx->seq = raw[1];
    rx->len = (uint8_t)(k - 4);
    memcpy(rx->payload, &raw[2], rx->len);
    return true;
}
