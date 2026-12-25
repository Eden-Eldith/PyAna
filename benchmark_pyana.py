"""Compare the object trie, packed rank intervals, literal arithmetic coding and whole-word search."""

from __future__ import annotations

import argparse
import gc
import gzip
from hashlib import sha256
import importlib.util
from math import prod
import os
from pathlib import Path
import platform
import random
from statistics import median
import sys
from time import perf_counter
import tracemalloc
from typing import Iterable


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "References" / "AI_analysis" / "PyAna_Arithmetic_Coding_Results.md"
STARTER = ROOT / "Wordlists" / "english_starter.txt"
FROZEN_SAMPLE = ROOT / "benchmarks" / "cmudict-18000.txt.gz"
SAMPLE_HASH = "8022156a431cc0642849d70ad5ecfa1fba6b5fbbee576d6207c10110e07a15a2"
REPEATS = 5
SAMPLE_SEED = 20261211
SAMPLE_WORDS = {"astronomer", "moon", "starer", "listen", "silent", "enlist", "tinsel"}
QUERIES = (
    ("listen", (6,)),
    ("listen", None),
    ("astronomer", (4, 6)),
    ("astronomer", None),
    ("dormitory", None),
    ("qzxjqz", None),
)
PRIMES = (
    2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41,
    43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101,
)


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


engine = load_module("bench_pyana_engine", "PyAna-Engine_V_1.0.3.py")
wordlists = load_module("bench_pyana_wordlists", "PyAna-Wordlists_V_1.0.3.py")


class _TrieNode:
    tail = ""
    __slots__ = (
        "children",
        "word",
        "word_id",
        "min_word_id",
        "max_word_id",
        "lengths_mask",
        "min_rem_len",
    )

    def __init__(self) -> None:
        self.children: dict[str, _TrieNode] = {}
        self.word: str | None = None
        self.word_id: int | None = None
        self.min_word_id = sys.maxsize
        self.max_word_id = -1
        self.lengths_mask = 0
        self.min_rem_len = sys.maxsize

    def candidates(
        self, required_ch: str | None, _counts: dict[str, int], _wildcards: int, _min_id: int
    ) -> Iterable[tuple[str, _TrieNode]]:
        if required_ch is None:
            return self.children.items()
        child = self.children.get(required_ch)
        return () if child is None else ((required_ch, child),)


class TrieBaseline(engine._AnagramSearch):
    """Original object trie, used as the reference search baseline."""

    def __init__(self, words: Iterable[str] = (), *, fold_accents: bool = False) -> None:
        self.fold_accents = fold_accents
        self.root = _TrieNode()
        self.max_word_length = 0
        sorted_items = engine._dictionary_entries(words, fold_accents=fold_accents)
        self.word_count = len(sorted_items)

        for word_id, (norm, display) in enumerate(sorted_items):
            word_len = len(norm)
            if word_len > self.max_word_length:
                self.max_word_length = word_len

            node = self.root
            node.lengths_mask |= 1 << word_len
            if word_len < node.min_rem_len:
                node.min_rem_len = word_len
            if word_id < node.min_word_id:
                node.min_word_id = word_id
            if word_id > node.max_word_id:
                node.max_word_id = word_id

            for idx, ch in enumerate(norm):
                child = node.children.get(ch)
                if child is None:
                    child = _TrieNode()
                    node.children[ch] = child
                node = child
                rem_len = word_len - (idx + 1)
                node.lengths_mask |= 1 << rem_len
                if rem_len < node.min_rem_len:
                    node.min_rem_len = rem_len
                if word_id < node.min_word_id:
                    node.min_word_id = word_id
                if word_id > node.max_word_id:
                    node.max_word_id = word_id

            node.word = display
            node.word_id = word_id


def letter_product(word):
    return prod(PRIMES[ord(letter) - ord("a")] for letter in word)


class WholeWordProducts:
    """ASCII benchmark baseline using exact multiset divisibility and whole-word recursion."""

    def __init__(self, words):
        self.entries = [
            (len(norm), letter_product(norm), display)
            for norm, display in engine._dictionary_entries(words, fold_accents=False)
        ]

    def solve(self, phrase, lengths):
        budget = letter_product(phrase)
        candidates = [
            entry for entry in self.entries
            if (entry[0] in lengths if lengths else entry[0] <= len(phrase))
            and budget % entry[1] == 0
        ]
        results = []
        chosen = []
        seen = set()

        def search(remaining, start):
            if remaining == 1:
                if lengths:
                    key = tuple(sorted(chosen))
                    if key in seen:
                        return
                    seen.add(key)
                results.append(" ".join(chosen))
                return

            target = lengths[len(chosen)] if lengths else None
            for position in range(start, len(candidates)):
                length, factors, display = candidates[position]
                if (target is None or length == target) and remaining % factors == 0:
                    chosen.append(display)
                    search(remaining // factors, position if lengths is None else 0)
                    chosen.pop()

        search(budget, 0)
        return results


def timed(call):
    durations = []
    for repeat in range(REPEATS):
        gc.collect()
        start = perf_counter()
        value = call()
        durations.append((perf_counter() - start) * 1000)
        if repeat < REPEATS - 1:
            del value
    return median(durations), value


def measure_build(factory, words):
    build_ms, tree = timed(lambda: factory(words))
    del tree
    gc.collect()
    tracemalloc.start()
    try:
        # Count dictionary-owned display strings even when a builder reuses its inputs.
        tree = factory(word.encode("utf-8").decode("utf-8") for word in words)
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return tree, build_ms, retained, peak


def installed_cmudict():
    spec = importlib.util.find_spec("speech_recognition")
    if spec is not None and spec.origin is not None:
        path = Path(spec.origin).parent / "pocketsphinx-data/en-US/pronounciation-dictionary.dict"
        if path.is_file():
            return path
    return None


def load_cmudict(path):
    raw = path.read_bytes()
    words = set()
    for line in raw.decode("utf-8-sig").splitlines():
        fields = line.split()
        if not fields:
            continue
        word = fields[0].split("(", 1)[0].lower()
        if word.isascii() and word.isalpha() and any(letter in word for letter in "aeiou"):
            words.add(word)
    return words, sha256(raw).hexdigest()


def word_digest(words):
    return sha256("\n".join(sorted(words)).encode("utf-8")).hexdigest()


def sample_words(words):
    anchors = sorted(words & SAMPLE_WORDS)
    sample = random.Random(SAMPLE_SEED).sample(sorted(words - SAMPLE_WORDS), 18000 - len(anchors))
    return sorted(anchors + sample)


def frozen_sample():
    with gzip.open(FROZEN_SAMPLE, "rt", encoding="ascii") as handle:
        words = handle.read().splitlines()
    if word_digest(words) != SAMPLE_HASH:
        raise ValueError("The bundled sample differs from the original workstation run.")
    return words


def linux_value(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip("\0\n ")
    except OSError:
        return ""


def cpu_name():
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    if sys.platform.startswith("linux"):
        model = linux_value("/proc/device-tree/model")
        if model:
            return model
        for line in linux_value("/proc/cpuinfo").splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or platform.machine()


def allocation(installed_ram_mib=None):
    """Keep visible resources separate from cgroup quotas and installed RAM."""
    fields = [f"{os.cpu_count()} logical CPUs visible"]
    if hasattr(os, "sched_getaffinity"):
        fields.append(f"{len(os.sched_getaffinity(0))} allowed by affinity")
    if sys.platform == "win32" and not installed_ram_mib:
        import ctypes

        kib = ctypes.c_ulonglong()
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kib)):
            installed_ram_mib = kib.value // 1024
    if installed_ram_mib:
        fields.append(f"{installed_ram_mib:,} MiB installed RAM")
    if sys.platform.startswith("linux"):
        for line in linux_value("/proc/meminfo").splitlines():
            if line.startswith("MemTotal:"):
                fields.append(f"{int(line.split()[1]) / 1024:,.1f} MiB kernel-visible RAM")
        root = Path("/sys/fs/cgroup")
        group = next((s[3:] for s in linux_value("/proc/self/cgroup").splitlines()
                      if s.startswith("0::")), "/")
        subdir = root / group.lstrip("/")
        # A container may expose its own cgroup as the mount root.
        if ".." in subdir.parts or not subdir.is_dir():
            subdir = root
        quotas, limits = [], []
        for directory in (subdir, *subdir.parents):
            cpu = linux_value(directory / "cpu.max").split()
            mem = linux_value(directory / "memory.max")
            if len(cpu) == 2 and cpu[0].isdigit():
                quotas.append(int(cpu[0]) / int(cpu[1]))
            if mem.isdigit():
                limits.append(int(mem))
            if directory == root:
                break
        if quotas:
            fields.append(f"{min(quotas):g} CPUs by cgroup quota")
        if limits:
            fields.append(f"{min(limits) / 2**20:,.1f} MiB cgroup memory limit")
    return ", ".join(fields)


def verify_ranks(tree, spellings):
    """Check every terminal in a tree-based index, including words absent from the clues."""
    def visit(node):
        if node.word_id is not None:
            yield node.word_id, node.word
        for _, child in node.candidates(None, {}, 1, 0):
            yield from visit(child)

    for expected, actual in zip(enumerate(spellings), visit(tree.root), strict=True):
        if expected != actual:
            raise AssertionError(f"Lexical rank mismatch: {expected!r} vs {actual!r}")


def verify_arithmetic_dictionary(tree, spellings):
    """Round-trip every individual dictionary entry through the arithmetic decoder."""
    if tree.word_count != len(spellings):
        raise AssertionError(f"Word count mismatch: {tree.word_count} vs {len(spellings)}")
    for idx, expected in enumerate(spellings):
        actual = tree.decode_word(idx)
        if actual != expected:
            raise AssertionError(f"Arithmetic decode mismatch at {idx}: {expected!r} vs {actual!r}")
    tree.dictionary.decode_calls = 0


def compare(name, words, heading="###", gpu_split=None):
    print(f"{name} ({len(words):,} words)", flush=True)
    word_hash = word_digest(words)
    lines = [
        f"{heading} {name} ({len(words):,} words)",
        "",
        f"Word list SHA-256 (sorted, newline-separated UTF-8) `{word_hash}`.",
        "",
        "| Method | Payload (KiB) | Build (ms) | Retained (KiB) | Peak build (KiB) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    methods = (
        ("Object trie", TrieBaseline),
        ("Packed intervals", engine.PackedIntervalTree),
        ("Arithmetic coded", engine.WordTree),
        ("Whole-word products", WholeWordProducts),
    )
    trees = []
    retained_sizes = []
    for label, factory in methods:
        tree, build_ms, retained, peak = measure_build(factory, words)
        trees.append(tree)
        retained_sizes.append(retained)
        payload = getattr(tree, "index_array_bytes", None)
        payload_cell = f"{payload / 1024:,.1f}" if payload is not None else "—"
        lines.append(
            f"| {label} | {payload_cell} | {build_ms:,.2f} | {retained / 1024:,.1f} | {peak / 1024:,.1f} |"
        )
        print(f"  {label} built", flush=True)

    trie, packed, ac_tree, whole_word = trees
    spellings = [entry[2] for entry in whole_word.entries]
    verify_ranks(packed, spellings)
    verify_arithmetic_dictionary(ac_tree, spellings)
    trie_retained, packed_retained, ac_retained, _ = retained_sizes
    lines.extend([
        "",
        f"Arithmetic-compressed dictionary `{ac_tree.compressed_dictionary_bytes:,}` B "
        f"(`{ac_tree.compressed_dictionary_bytes / 1024:,.1f}` KiB) + numeric search keys "
        f"`{ac_tree.search_index_bytes:,}` B (`{ac_tree.search_index_bytes / 1024:,.1f}` KiB) = "
        f"**`{ac_tree.storage_bytes:,}` B (`{ac_tree.storage_bytes / 1024:,.1f}` KiB)** combined "
        f"(`{100 * (1 - ac_tree.storage_bytes / packed.index_array_bytes):.1f}%` smaller than the "
        f"`{packed.index_array_bytes:,}` B packed-interval arrays; "
        f"**`{trie_retained / ac_retained:.1f}×` smaller** in retained Python memory than the object trie, "
        f"vs `{trie_retained / packed_retained:.1f}×` for packed intervals).",
        "",
    ])
    if gpu_split:
        from benchmarks.native import CudaSearch

        # Feed GPU-returned word ranks directly into the ArithmeticDictionary decoder.
        cuda = CudaSearch(packed, ac_tree.dictionary, gpu_split)
        cuda.solve(*QUERIES[0])  # Exclude CUDA context creation and compilation.
        lines.extend([
            f"{cuda.device}, {cuda.version}. One upload of {cuda.device_bytes:,} index bytes "
            f"took {cuda.upload_ms:.3f} ms; host keeps `{cuda.host_dictionary_bytes:,}` B "
            "arithmetic-compressed dictionary (no uncompressed word list).",
            "",
        ])
        print(f"  {cuda.device} loaded {cuda.device_bytes:,} bytes", flush=True)
    lines.extend([
        "| Phrase | Lengths | Answers | Decoded | Trie (ms) | Packed (ms) | Arithmetic (ms) | Products (ms) |"
        + (" CUDA+AC (ms) |" if gpu_split else ""),
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |" + (" ---: |" if gpu_split else ""),
    ])
    for phrase, lengths in QUERIES:
        trie_ms, reference = timed(lambda: trie.find_anagrams(phrase, word_lengths=lengths, time_limit=None))
        packed_ms, packed_res = timed(
            lambda: packed.find_anagrams(phrase, word_lengths=lengths, time_limit=None)
        )
        ac_ms, ac_res = timed(
            lambda: ac_tree.find_anagrams(phrase, word_lengths=lengths, time_limit=None)
        )
        whole_ms, whole_results = timed(lambda: whole_word.solve(phrase, lengths))
        if packed_res.anagrams != reference.anagrams or packed_res.nodes_visited > reference.nodes_visited:
            raise AssertionError(f"Packed-interval search differs on {name} / {phrase} / {lengths}.")
        if ac_res.anagrams != reference.anagrams:
            raise AssertionError(f"Arithmetic-coded search differs on {name} / {phrase} / {lengths}.")
        if not reference.anagrams and ac_res.words_decoded != 0:
            raise AssertionError(f"Expected 0 decoded words on empty query {phrase}, got {ac_res.words_decoded}.")
        if sorted(whole_results) != sorted(reference.anagrams):
            raise AssertionError(f"Whole-word search differs on {name} / {phrase} / {lengths}.")
        cuda_column = ""
        if gpu_split:
            gpu_ms, gpu_results = timed(lambda: cuda.solve(phrase, lengths))
            if gpu_results != reference.anagrams:
                raise AssertionError(f"CUDA search differs on {name} / {phrase} / {lengths}.")
            if not reference.anagrams and cuda.last_words_decoded != 0:
                raise AssertionError("Expected 0 CUDA decoded words on empty query.")
            cuda_column = f" {gpu_ms:,.3f} |"
        enumeration = ", ".join(map(str, lengths)) if lengths else "Any"
        lines.append(
            f"| `{phrase}` | {enumeration} | {len(ac_res.anagrams):,} | "
            f"{ac_res.words_decoded:,} | "
            f"{trie_ms:,.3f} | {packed_ms:,.3f} | {ac_ms:,.3f} | {whole_ms:,.3f} |{cuda_column}"
        )
        print(
            f"  {phrase} ({enumeration}) agreed on {len(ac_res.anagrams):,} solutions "
            f"({ac_res.words_decoded:,} words arithmetic-decoded)",
            flush=True,
        )
    lines.append("")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    dictionaries = parser.add_mutually_exclusive_group()
    dictionaries.add_argument("--cmudict", type=Path, help="raw pronunciation dictionary for larger runs")
    dictionaries.add_argument("--wordlist", type=Path, help="benchmark one PyAna ASCII wordlist")
    dictionaries.add_argument("--sample-only", action="store_true", help="use the frozen 18,000-word sample")
    dictionaries.add_argument("--export-k10", action="store_true", help="generate the K10 header and exit")
    parser.add_argument("--gpu", action="store_true", help="also run CUDA search with CuPy")
    parser.add_argument("--gpu-split", type=int, choices=(3, 4, 5), help="CUDA prefix length (default 5)")
    parser.add_argument("--installed-ram-mib", type=int, help="installed RAM, e.g. the Pi board's rated capacity")
    parser.add_argument("--append", action="store_true", help="append to the results log instead of printing")
    args = parser.parse_args()
    if args.export_k10:
        from benchmarks.native import export_k10

        words = frozen_sample()
        packed = engine.PackedIntervalTree(words)
        ac_tree = engine.WordTree(words)
        verify_ranks(packed, words)
        verify_arithmetic_dictionary(ac_tree, words)
        print(f"Wrote {export_k10(packed, words, QUERIES, TrieBaseline(words), ac_dict=ac_tree.dictionary)}")
        return
    if args.gpu and importlib.util.find_spec("cupy") is None:
        parser.error("--gpu requires CuPy with a working CUDA device.")
    if args.gpu_split and not args.gpu:
        parser.error("--gpu-split requires --gpu.")
    split = (args.gpu_split or 5) if args.gpu else None
    if args.installed_ram_mib is not None and args.installed_ram_mib <= 0:
        parser.error("--installed-ram-mib must be positive.")

    cpu = cpu_name()
    lines = [
        f"## PyAna {engine.__version__} (literal arithmetic coding) on {cpu}"
        + (f" with CUDA split at {split}" if split else ""),
        "",
        f"{platform.system()} {platform.version()}, Python {platform.python_version()}. "
        f"{allocation(args.installed_ram_mib)}.",
        "",
        f"Times are medians of {REPEATS} runs. A separate `tracemalloc` build measures retained dictionary "
        "allocations and peak construction allocations, excluding the input list, interpreter and results. "
        "`Arithmetic coded` keeps all spellings arithmetic-encoded in memory, searches separate numeric keys, "
        "and arithmetic-decodes only winning word IDs (0 spellings decoded on unsuccessful queries).",
        "",
    ]
    if args.gpu:
        lines.extend([
            f"The CUDA kernel divides each search by the first {split} input positions consumed over the packed "
            "rank index and returns 1-based word IDs, which the host decodes directly through `ArithmeticDictionary` "
            "(without keeping an uncompressed word list).",
            "",
        ])
    if args.wordlist is not None:
        words = wordlists.load_wordlist(args.wordlist)
        if not words or any(not engine.normalize_letter_text(word).isascii() for word in words):
            parser.error("--wordlist requires a nonempty dictionary that normalises to ASCII letters.")
        corpora = [(args.wordlist.stem, words)]
        source_hash = sha256(args.wordlist.read_bytes()).hexdigest()
        lines.extend([f"PyAna loaded `{args.wordlist.name}` (raw SHA-256 `{source_hash}`).", ""])
    elif args.sample_only:
        corpora = [("CMUdict sample", frozen_sample())]
        lines.extend([f"Frozen workstation sample, seed `{SAMPLE_SEED}`.", ""])
    else:
        corpora = [("Bundled starter", wordlists.load_wordlist(STARTER))]
        cmu_path = args.cmudict or installed_cmudict()
        if cmu_path is not None:
            cmu_words, source_hash = load_cmudict(cmu_path)
            lines.extend([
                f"CMUdict source `{cmu_path.name}`, raw SHA-256 `{source_hash}`. "
                "The filter keeps unique ASCII alphabetic words containing a, e, i, o or u.",
                "",
            ])
            if len(cmu_words) > 18000:
                sample = sample_words(cmu_words)
                corpora.append(("CMUdict sample", sample))
                match = "matches" if word_digest(sample) == SAMPLE_HASH else "differs from"
                lines.extend([
                    f"The sample uses seed `{SAMPLE_SEED}` and anchors "
                    f"`{', '.join(sorted(cmu_words & SAMPLE_WORDS))}`. "
                    f"Its vocabulary {match} the frozen workstation sample.",
                    "",
                ])
            corpora.append(("CMUdict full", sorted(cmu_words)))
        else:
            corpora.append(("CMUdict sample", frozen_sample()))
            lines.extend(["No raw CMUdict found. Used the bundled 18,000-word sample.", ""])

    for name, words in corpora:
        lines.extend(compare(name, words, gpu_split=split))
    methods = (
        "packed-interval CPU, arithmetic-coded CPU and CUDA+AC searches"
        if args.gpu
        else "packed-interval and arithmetic-coded CPU searches"
    )
    lines.extend([
        f"All {sum(len(words) for _, words in corpora):,} lexical ranks and arithmetic-decoded spellings "
        f"round-tripped identically. Across {len(corpora) * len(QUERIES)} queries, {methods} "
        "matched the object trie in exact answer order and whole-word search agreed on the complete answer sets.",
        "",
    ])
    report = "\n".join(lines)
    if args.append:
        with REPORT.open("a", encoding="utf-8") as log:
            log.write("\n---\n\n" + report)
        print(f"Appended to {REPORT.relative_to(ROOT)}")
    else:
        print(report)


if __name__ == "__main__":
    main()
