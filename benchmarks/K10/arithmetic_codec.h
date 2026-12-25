// Standalone 32-bit integer arithmetic decoder matching ArithmeticDictionary in PyAna-Engine.
// Decodes individual 0-based word ranks on demand without decompressing other entries.
#pragma once

#include <cstdint>
#include "packed_search.h"

namespace pyana {

struct ArithmeticDict {
    unsigned word_count;
    unsigned order;
    unsigned num_syms;
    const unsigned char *alphabet;
    const uint16_t *cum_flat;
    const uint32_t *block_offsets;
    const unsigned char *bit_lengths;
    const unsigned char *bitstream;
    unsigned bitstream_len;

    unsigned decode(unsigned word_id, char *out, unsigned max_out) const {
        if (word_id >= word_count) {
            if (max_out) out[0] = '\0';
            return 0;
        }
        constexpr uint32_t HALF = 1U << 31;
        constexpr uint32_t QUARTER = 1U << 30;
        constexpr uint32_t THREE_QUARTERS = 3U << 30;
        constexpr uint32_t MASK = 0xFFFFFFFFU;

        const unsigned block = word_id >> 6;  // BLOCK_SIZE == 64
        const unsigned base_idx = block << 6;
        uint32_t bit_start = block_offsets[block];
        for (unsigned i = base_idx; i < word_id; ++i) {
            bit_start += bit_lengths[i];
        }
        const uint32_t blen = bit_lengths[word_id];
        const uint32_t bit_end = bit_start + blen;

        uint32_t value = 0;
        uint32_t pos = bit_start;
        for (unsigned k = 0; k < 32; ++k) {
            value <<= 1;
            if (pos < bit_end) {
                const uint32_t byte_idx = pos >> 3;
                if (byte_idx < bitstream_len) {
                    value |= (bitstream[byte_idx] >> (7 - (pos & 7))) & 1U;
                }
                ++pos;
            }
        }

        uint32_t low = 0;
        uint32_t high = MASK;
        unsigned ctx_offset = 0;
        const unsigned stride = num_syms + 1;
        unsigned len = 0;

        while (true) {
            const uint64_t total = cum_flat[ctx_offset + stride - 1];
            const uint64_t span = uint64_t(high) - uint64_t(low) + 1ULL;
            const uint64_t scaled = ((uint64_t(value - low) + 1ULL) * total - 1ULL) / span;

            unsigned lo = 0, hi = num_syms;
            while (lo + 1 < hi) {
                const unsigned mid = (lo + hi) >> 1;
                if (cum_flat[ctx_offset + mid] <= scaled) {
                    lo = mid;
                } else {
                    hi = mid;
                }
            }
            const unsigned sym = lo;
            if (sym == 0) break;  // EOW
            if (len + 1 < max_out) {
                out[len] = static_cast<char>(alphabet[sym - 1]);
            }
            ++len;

            high = static_cast<uint32_t>(low + (span * cum_flat[ctx_offset + sym + 1]) / total - 1ULL);
            low = static_cast<uint32_t>(low + (span * cum_flat[ctx_offset + sym]) / total);

            while (true) {
                if (high < HALF) {
                } else if (low >= HALF) {
                    value -= HALF;
                    low -= HALF;
                    high -= HALF;
                } else if (low >= QUARTER && high < THREE_QUARTERS) {
                    value -= QUARTER;
                    low -= QUARTER;
                    high -= QUARTER;
                } else {
                    break;
                }
                low <<= 1;
                high = (high << 1) | 1U;
                value <<= 1;
                if (pos < bit_end) {
                    const uint32_t b_idx = pos >> 3;
                    if (b_idx < bitstream_len) {
                        value |= (bitstream[b_idx] >> (7 - (pos & 7))) & 1U;
                    }
                    ++pos;
                }
            }

            if (order == 1) {
                ctx_offset = sym * stride;
            }
        }

        if (max_out) {
            out[len < max_out ? len : max_out - 1] = '\0';
        }
        return len;
    }

    unsigned decode_answer(const Answer &ans, char *out, unsigned max_out) const {
        unsigned pos = 0;
        for (unsigned i = 0; i < max_letters && ans.words[i]; ++i) {
            if (i > 0) {
                if (pos + 1 < max_out) out[pos] = ' ';
                ++pos;
            }
            char word_buf[64];
            const unsigned wlen = decode(unsigned(ans.words[i]) - 1U, word_buf, sizeof(word_buf));
            for (unsigned k = 0; k < wlen; ++k) {
                if (pos + 1 < max_out) out[pos] = word_buf[k];
                ++pos;
            }
        }
        if (max_out) {
            out[pos < max_out ? pos : max_out - 1] = '\0';
        }
        return pos;
    }
};

}  // namespace pyana
