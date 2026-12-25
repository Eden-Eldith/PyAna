"""Run the packed benchmark on CUDA or prepare the index and arithmetic codec for K10."""

from array import array
import importlib.util
from pathlib import Path
import sys
from time import perf_counter


K10 = Path(__file__).resolve().parent / "K10"
ROOT = Path(__file__).resolve().parent.parent
TYPES = {1: "unsigned char", 2: "unsigned short", 4: "unsigned int"}
FIELDS = ("letters", "cuts", "children", "masks", "tails", "text")
MAX_LETTERS = 10


def _load_engine():
    if "pyana_engine" in sys.modules:
        return sys.modules["pyana_engine"]
    if "bench_pyana_engine" in sys.modules:
        return sys.modules["bench_pyana_engine"]
    spec = importlib.util.spec_from_file_location("native_pyana_engine", ROOT / "PyAna-Engine_V_1.0.3.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["native_pyana_engine"] = module
    spec.loader.exec_module(module)
    return module


def buffers(tree):
    index = tree._index
    if index.letters.itemsize != 1:
        raise ValueError("The native benchmark requires ASCII words.")
    masks = index.length_masks
    if index.long_masks:
        # The fixed clues only inspect suffix lengths 0..10.
        masks = masks[:]
        for position, mask in index.long_masks.items():
            masks[position] = mask & 0xFFFFFFFF
    return (index.letters, index.cuts, index.child_starts, masks,
            index.tail_starts, index.tails)


def boundary_bits(phrase, lengths):
    if not (3 <= len(phrase) <= MAX_LETTERS and phrase.isascii()
            and phrase.isalpha() and phrase.islower()):
        raise ValueError("Native benchmark clues require 3–10 lowercase ASCII letters.")
    ends = 0
    if lengths:
        if min(lengths) <= 0 or sum(lengths) != len(phrase) or len(set(lengths)) != len(lengths):
            raise ValueError("Native benchmark enumerations require distinct lengths covering the clue.")
        offset = 0
        for length in lengths:
            offset += length
            ends |= 1 << (offset - 1)
    return ends


class CudaSearch:
    """One CUDA lane per ordered sequence of initial input positions.

    Accepts an ArithmeticDictionary (recommended: keeps host dictionary compressed
    and decodes only winning ranks) or a legacy spelling sequence.
    """

    def __init__(self, tree, decoder, split_depth=5):
        import cupy as cp
        import numpy as np

        self.cp, self.np = cp, np
        if split_depth not in (3, 4, 5):
            raise ValueError("CUDA split depth must be 3, 4 or 5.")
        self.split_depth = split_depth
        self.decoder = decoder
        self.uses_arithmetic_decoder = hasattr(decoder, "decode")
        self.host_dictionary_bytes = getattr(decoder, "storage_bytes", 0)
        self.last_words_decoded = 0
        device = cp.cuda.runtime.getDeviceProperties(cp.cuda.Device().id)
        self.device = device["name"].decode()
        runtime = cp.cuda.runtime.runtimeGetVersion()
        self.version = f"CuPy {cp.__version__}, CUDA runtime {runtime // 1000}.{runtime % 1000 // 10}"
        data = buffers(tree)
        widths = [a.itemsize for a in data[1:5]]
        names = ("Rank", "ChildOffset", "Mask", "TailOffset")
        definitions = "".join(f"using {k} = {TYPES[w]};\n" for k, w in zip(names, widths))
        definitions += f"constexpr unsigned split_depth = {split_depth};\n"
        self.dtype = np.dtype(f"u{widths[0]}")
        src = definitions + (K10 / "packed_search.h").read_text(encoding="utf-8")
        self.kernel = cp.RawKernel(src, "parallel_search", options=("-std=c++14",))
        self.kernel.compile()
        start = perf_counter()
        self.index = tuple(cp.asarray(np.frombuffer(a, dtype=a.typecode if isinstance(a, array) else "B"))
                           for a in data)
        cp.cuda.get_current_stream().synchronize()
        self.upload_ms = (perf_counter() - start) * 1000
        self.device_bytes = sum(a.nbytes for a in self.index)

    def _format_ranks(self, ranks):
        if self.uses_arithmetic_decoder:
            cache = {}
            out = []
            decode = self.decoder.decode
            for row in ranks:
                parts = []
                for one_based in row:
                    if not one_based:
                        break
                    wid = one_based - 1
                    word = cache.get(wid)
                    if word is None:
                        word = decode(wid)
                        cache[wid] = word
                    parts.append(word)
                out.append(" ".join(parts))
            self.last_words_decoded = len(cache)
            return out
        self.last_words_decoded = 0
        return [" ".join(self.decoder[i - 1] for i in row if i) for row in ranks]

    def solve(self, phrase, lengths):
        cp, np = self.cp, self.np
        size = len(phrase)
        ends = boundary_bits(phrase, lengths)
        lanes = size ** min(size, self.split_depth)
        clue = cp.asarray(np.frombuffer(phrase.encode("ascii"), dtype="B"))
        capacity = 128
        while True:
            out = cp.empty((capacity, MAX_LETTERS), dtype=self.dtype)
            count = cp.zeros(1, dtype=np.uint32)
            self.kernel(((lanes + 63) // 64,), (64,),
                        (*self.index, clue, np.uint32(size), np.uint32(ends),
                         np.uint32(lanes), out, np.uint32(capacity), count))
            found = int(count.get()[0])
            if found <= capacity:
                break
            # Count even when the first buffer fills. Replay with the exact
            # capacity, keeping both launches inside the measured query.
            capacity = found
        ranks = out[:found].get().tolist()
        ranks.sort()
        return self._format_ranks(ranks)


def _format_c_array(ctype: str, name: str, values) -> list[str]:
    out = [f"static const {ctype} {name}[] = {{"]
    for pos in range(0, len(values), 24):
        out.append("    " + ", ".join(map(str, values[pos:pos + 24])) + ",")
    out.append("};")
    return out


def export_k10(tree, words, queries, reference, path=K10 / "pyana_sample.h", ac_dict=None):
    """Embed the six packed search arrays, arithmetic-compressed dictionary, and reference answers."""
    data = buffers(tree)
    if (tree.word_count != 18000 or [a.itemsize for a in data[1:5]] != [2, 2, 4, 2]
            or tree.index_array_bytes != 310075):
        raise ValueError("K10 export requires the pinned CMUdict sample and its 16-bit offsets.")
    if ac_dict is None:
        engine = _load_engine()
        entries = engine._dictionary_entries(words, fold_accents=False)
        ac_dict = engine.ArithmeticDictionary([display for _, display in entries])
    if ac_dict.long_lengths:
        raise ValueError("K10 C++ header expects per-word encoded bit lengths < 255.")

    ranks = {word: i for i, word in enumerate(words, 1)}
    lines = [
        "// Generated by benchmark_pyana.py --export-k10. See CMUdict-LICENSE.txt.",
        '#include "arithmetic_codec.h"',
        "namespace pyana {",
    ]
    for name, values in zip(FIELDS, data):
        ctype = TYPES[values.itemsize] if isinstance(values, array) else "unsigned char"
        lines.extend(_format_c_array(ctype, name, values))

    lines.extend(_format_c_array("unsigned char", "ac_alphabet", ac_dict.alphabet))
    lines.extend(_format_c_array("uint16_t", "ac_cum_flat", ac_dict.cum_flat))
    lines.extend(_format_c_array("uint32_t", "ac_block_offsets", ac_dict.block_offsets))
    lines.extend(_format_c_array("unsigned char", "ac_bit_lengths", ac_dict.bit_lengths))
    lines.extend(_format_c_array("unsigned char", "ac_bitstream", ac_dict.bitstream))
    lines.extend([
        "static const ArithmeticDict compressed_dict = {",
        f"    {ac_dict.word_count}u, {ac_dict.order}u, {ac_dict.num_syms}u,",
        "    ac_alphabet, ac_cum_flat, ac_block_offsets, ac_bit_lengths,",
        f"    ac_bitstream, {len(ac_dict.bitstream)}u",
        "};",
        "struct Case { const char *phrase; unsigned size, ends, start, count; };",
        "static const Case cases[] = {",
    ])
    rows = []
    texts = []
    capacity = 0
    for phrase, lengths in queries:
        answers = reference.find_anagrams(phrase, word_lengths=lengths, time_limit=None).anagrams
        ends = boundary_bits(phrase, lengths)
        lines.append(f'    {{"{phrase}", {len(phrase)}, {ends}, {len(rows)}, {len(answers)}}},')
        capacity = max(capacity, len(answers))
        rows.extend("    {{" + ", ".join(str(ranks[w]) for w in text.split()) + "}},"
                    for text in answers)
        texts.extend(f'    "{text}",' for text in answers)
    lines.extend([
        "};",
        f"constexpr unsigned capacity = {capacity};",
        "static const Answer expected[] = {",
        *rows,
        "};",
        "static const char *const expected_text[] = {",
        *texts,
        "};",
        "}  // namespace pyana",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
