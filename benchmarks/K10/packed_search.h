// Native experiment for PyAna's six ASCII benchmark queries. The Python
// solver owns the full option set. Both targets read its packed index directly.
#pragma once

#ifdef __CUDACC__
#define PYANA_DEVICE __device__ __forceinline__
#else
#define PYANA_DEVICE inline
// Widths selected by the engine for the frozen 18,000-word sample.
using Rank = unsigned short;
using ChildOffset = unsigned short;
using TailOffset = unsigned short;
using Mask = unsigned int;
#endif

namespace pyana {
constexpr unsigned max_letters = 10;

struct Index {
    const unsigned char *letters;
    const Rank *cuts;
    const ChildOffset *children;
    const Mask *masks;
    const TailOffset *tails;
    const unsigned char *text;
};

// One-based ranks, with zero padding. A terminal always takes the first
// unit of mass in its interval, even when it also has continuations.
struct Answer { Rank words[max_letters]; };

struct Frame {
    unsigned node, low, next, available, used, words;
};

struct Workspace {
    // One pending sibling and at most one continuation per consumed letter.
    Frame stack[2 * max_letters + 1];
    Rank chosen[max_letters];
    unsigned positions[26];
};

// For unrestricted queries, ranks are nondecreasing. The two constrained
// queries have distinct slot sizes so there are no equivalent permutations.
// ends has bit i set when a word must finish after letter i+1, or is zero.
PYANA_DEVICE void search(Index index, Workspace &work, const char *phrase,
                         unsigned size, unsigned ends, Answer *out,
                         unsigned capacity, unsigned *count) {
    for (unsigned i = 0; i < 26; ++i) work.positions[i] = 0;
    for (unsigned i = 0; i < size; ++i)
        work.positions[phrase[i] - 'a'] |= 1u << i;

#ifdef __CUDACC__
    // Partition by the first few consumed input positions, even across
    // packed edges or word boundaries. Always take the lowest unused copy
    // of a letter so exactly one lane owns each answer.
    unsigned lane = blockDim.x * blockIdx.x + threadIdx.x;
    unsigned pins[split_depth];
    for (unsigned i = 0; i < split_depth; ++i) {
        pins[i] = 1u << (lane % size);
        lane /= size;
    }
#endif
    unsigned top = 1;
    work.stack[0] = {0, 0, index.children[0], (1u << size) - 1, 0, 0};
    while (top) {
        Frame &f = work.stack[top - 1];
        if (f.next == index.children[f.node + 1]) {
            --top;
            continue;
        }
        const unsigned edge = f.next++;
        const unsigned minimum = (!ends && f.words) ? work.chosen[f.words - 1] : 0;
        if (f.low + index.cuts[edge] <= minimum) continue;

        const unsigned start = index.tails[edge], stop = index.tails[edge + 1];
        const unsigned used = f.used + 1 + stop - start;
        if (used > size) continue;
        const unsigned mask = index.masks[edge];
        unsigned target = size;
        if (ends) {
            target = f.used + 1;
            while (!(ends & (1u << (target - 1)))) ++target;
            if (used > target || !(mask & (1u << (target - used)))) continue;
        } else if (!(mask & ((2u << (size - used)) - 1))) {
            continue;
        }

        unsigned available = f.available;
        unsigned pos = f.used;
        for (; pos < used; ++pos) {
            const unsigned ch = pos == f.used ? index.letters[edge]
                : index.text[start + pos - f.used - 1];
            const unsigned bits = work.positions[ch - 'a'] & available;
            if (!bits) break;
            const unsigned take = bits & -bits;
#ifdef __CUDACC__
            if (pos < split_depth && take != pins[pos]) break;
#endif
            available ^= take;
        }
        if (pos != used) continue;

        const unsigned low = f.low + (edge == index.children[f.node]
            ? index.masks[f.node] & 1u : index.cuts[edge - 1]);
        // Push the continuation first so a shorter word is emitted first.
        if (used < target && mask > 1)
            work.stack[top++] = {edge, low, index.children[edge], available, used, f.words};
        if (!(mask & 1) || low < minimum || (ends && used != target)) continue;
        work.chosen[f.words] = static_cast<Rank>(low);
        if (used < size) {
            work.stack[top++] = {0, 0, index.children[0], available, used, f.words + 1};
        } else {
#ifdef __CUDACC__
            const unsigned slot = atomicAdd(count, 1u);
#else
            const unsigned slot = (*count)++;
#endif
            if (slot < capacity) {
                for (unsigned i = 0; i < max_letters; ++i)
                    out[slot].words[i] = i <= f.words ? work.chosen[i] + 1 : 0;
            }
        }
    }
}

#ifdef __CUDACC__
extern "C" __global__ void parallel_search(
    const unsigned char *letters, const Rank *cuts, const ChildOffset *children,
    const Mask *masks, const TailOffset *tails, const unsigned char *text,
    const char *phrase, unsigned size, unsigned ends, unsigned lanes,
    Answer *out, unsigned capacity, unsigned *count) {
    if (blockDim.x * blockIdx.x + threadIdx.x >= lanes) return;
    Workspace work;
    search({letters, cuts, children, masks, tails, text}, work, phrase, size, ends,
           out, capacity, count);
}
#endif
}  // namespace pyana
#undef PYANA_DEVICE
