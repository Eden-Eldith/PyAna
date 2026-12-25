#pragma once

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "pyana_sample.h"

#ifdef ARDUINO
#include <Arduino.h>
#include <esp_heap_caps.h>
#include <esp_timer.h>
#define PRINT Serial.printf
#else
#include <chrono>
#define PRINT std::printf
#endif

namespace pyana {
constexpr unsigned repeats = 5;
constexpr unsigned index_bytes = sizeof(letters) + sizeof(cuts) + sizeof(children)
    + sizeof(masks) + sizeof(tails) + sizeof(text);
constexpr unsigned compressed_dict_bytes = 8u + sizeof(ac_alphabet) + sizeof(ac_cum_flat)
    + sizeof(ac_block_offsets) + sizeof(ac_bit_lengths) + sizeof(ac_bitstream);
static_assert(index_bytes == 310075, "Unexpected CMUdict sample layout");

inline long long now_ns() {
#ifdef ARDUINO
    return esp_timer_get_time() * 1000;
#else
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
#endif
}

inline double median_ms(long long (&times)[repeats]) {
    std::sort(times, times + repeats);
    return times[repeats / 2] / 1e6;
}

// Separate blocks let the internal SRAM run use more than one heap region.
// Search frames and all result rows share the same budget as the index.
struct Storage {
    unsigned caps;
    unsigned left;
    void *blocks[8] = {};
    unsigned allocated = 0;

    Storage(unsigned caps, unsigned budget) : caps(caps), left(budget) {}

    ~Storage() {
        while (allocated) std::free(blocks[--allocated]);
    }

    template<class T> T *reserve(unsigned length) {
        unsigned bytes = length * sizeof(T);
        if (bytes > left) return nullptr;
#ifdef ARDUINO
        void *p = heap_caps_malloc(bytes, caps);
#else
        void *p = std::malloc(bytes);
#endif
        if (!p) return nullptr;
        left -= bytes;
        blocks[allocated++] = p;
        return static_cast<T *>(p);
    }

    template<class T, size_t N> const T *load(const T (&data)[N]) {
        T *p = reserve<T>(N);
        if (p) std::memcpy(p, data, sizeof(data));
        return p;
    }
};

inline bool run(const char *mode, unsigned budget, unsigned caps, bool direct = false) {
    PRINT("\n%s, cap %u B, prebuilt index %u B, arithmetic dict %u B, workspace %u B, results %u B\n",
          mode, budget, index_bytes, compressed_dict_bytes,
          unsigned(sizeof(Workspace)), unsigned(sizeof(Answer) * capacity));
#ifdef ARDUINO
    const unsigned before = heap_caps_get_free_size(caps);
    PRINT("Free %u B, largest block %u B\n", before, unsigned(heap_caps_get_largest_free_block(caps)));
#endif
    long long load_times[repeats];
    for (unsigned i = 0; i < repeats; ++i) {
        Storage storage{caps, budget};
        auto start = now_ns();
        Index index = direct
            ? Index{letters, cuts, children, masks, tails, text}
            : Index{storage.load(letters), storage.load(cuts), storage.load(children),
                    storage.load(masks), storage.load(tails), storage.load(text)};
        load_times[i] = now_ns() - start;
        Workspace *work = storage.reserve<Workspace>(1);
        Answer *answers = storage.reserve<Answer>(capacity);
        const unsigned blocks = direct ? 2 : 8;
        if (storage.allocated != blocks) {
            PRINT("Does not fit. Allocated %u of %u blocks (%u B).\n",
                  storage.allocated, blocks, budget - storage.left);
            return false;
        }
        if (i + 1 < repeats) continue;
        if (!direct) PRINT("Median load %.6f ms\n", median_ms(load_times));
        PRINT("Allocation payload %u B\n", budget - storage.left);
#ifdef ARDUINO
        PRINT("Heap delta %ld B\n", long(before) - long(heap_caps_get_free_size(caps)));
#endif
        for (const Case &q : cases) {
            long long times[repeats];
            long long decode_times[repeats];
            for (unsigned r = 0; r < repeats; ++r) {
                unsigned count = 0;
                start = now_ns();
                search(index, *work, q.phrase, q.size, q.ends, answers, capacity, &count);
                times[r] = now_ns() - start;
                if (count != q.count || (count && std::memcmp(
                        answers, expected + q.start, sizeof(Answer) * count))) {
                    PRINT("%s failed ordered rank comparison (%u results)\n", q.phrase, count);
                    return false;
                }
                char text_buf[128];
                const auto dec_start = now_ns();
                for (unsigned j = 0; j < count; ++j) {
                    compressed_dict.decode_answer(answers[j], text_buf, sizeof(text_buf));
                    if (std::strcmp(text_buf, expected_text[q.start + j]) != 0) {
                        PRINT("%s failed arithmetic decode at row %u (%s vs %s)\n",
                              q.phrase, j, text_buf, expected_text[q.start + j]);
                        return false;
                    }
                }
                decode_times[r] = now_ns() - dec_start;
            }
            PRINT("%s %s, %u results, search %.6f ms, decode %.6f ms, ordered ranks + arithmetic decode OK\n",
                  q.phrase, q.ends ? "fixed" : "any", q.count, median_ms(times), median_ms(decode_times));
        }
#ifdef ARDUINO
        PRINT("Minimum free task stack since startup %u B\n", unsigned(uxTaskGetStackHighWaterMark(nullptr)));
#endif
    }
    return true;
}
}  // namespace pyana
#undef PRINT
