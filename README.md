# PyAna 1.0.3 — Cryptic Crossword Anagramiser

A multi-word anagram solver and Tkinter desktop application for cryptic crosswords.

PyAna grew out of using Andrew Gay's anagramiser for OSINT. It follows the recursive problem specification Andrew published and explores how tightly a large dictionary and its search representation can fit inside his historical **1 MiB** memory budget. Andrew's original tree ran on UNIX; getting about 18,000 words onto his 1 MB 8086 PC took a roughly twentyfold reduction in tree size. That constraint sets the baseline for PyAna's compression and hardware experiments. [Andy's live solver](https://www.ssynth.co.uk/~gay/anagram.html) · [Original write-up](https://www.ssynth.co.uk/~gay/anagabout.html)

## Features

- **Arithmetic-compressed dictionary & selective answer decoder ([PyAna-Engine_V_1.0.3.py](./PyAna-Engine_V_1.0.3.py))**
  - Implements literal 32-bit fixed-precision **arithmetic encoding and decoding** ([Arithmetic coding.md](https://en.wikipedia.org/wiki/Arithmetic_coding)) over dictionary spellings, keeping the entire wordlist entropy-compressed in memory and arithmetic-decoding **only** matched answer IDs (`0` spellings decoded on unsuccessful searches).
  - Searches separate compact numeric keys (3-letter prefix buckets with frequency-ordered prime-tail varints), fitting **109,170 words + search keys inside 966.3 KiB (`989,507` B)** — under Andy's 1 MiB ceiling even in retained Python `tracemalloc` memory (`969.4` KiB).
  - Retains the `1.0.2` cumulative rank-interval trie cleanly as `PackedIntervalTree` (`backend="packed_intervals"`) for benchmark comparisons and GPU/microcontroller rank search.
  - **Multi-word length constraints**: Specify exact word lengths (e.g. `4, 5`, `3 7 6`, or `(4,5)`).
  - **Crossword pattern masks**: Constrain known intersecting letter positions (e.g. `_a__ _o___` or `?a??`), using `_`, `?`, `.`, or `*` for unknown slots.
  - **Checking letters** follow [Andy's solver](https://www.ssynth.co.uk/~gay/anagram.html). Each non-letter occupies one unknown position. Word breaks can remain open.
  - **Input wildcards & required letters**: Use `?` or `*` in the input phrase for missing letters and optionally specify letters known to appear in the solution.
  - **Unique word-set deduplication**: Lists phrases using the same multiset of words only once (e.g. `cat dog` without repeating `dog cat`), with an option to enumerate all word-order permutations.
  - **Proper-noun capitalisation**: Encodes and recovers exact dictionary capitalisation for proper nouns (e.g. `London`, `Tom Marvolo Riddle`) directly inside the arithmetic-compressed bitstream while preferring lowercase forms when both exist.
  - **Elapsed wall-clock time limit**: Defaults to `12.0` seconds and appends `**time limit exceeded**` at the end of the results if reached, matching the original spec.
- **Dictionary & Wordlist Manager ([PyAna-Wordlists_V_1.0.3.py](./PyAna-Wordlists_V_1.0.3.py))**:
  - Automatically discovers `.txt`, `.dict`, `.dic`, `.lst`, and `.words` dictionaries in [Wordlists/](./Wordlists).
  - Includes the starter dictionary. Nathan Long’s larger list is a separate download (see below).
  - Use **Fold accents** to let `face` match `Café` in an imported dictionary. The arithmetic-compressed dictionary retains the original UTF-8 spelling for display.
- **Desktop GUI ([PyAna-GUI_V_1.0.3.py](./PyAna-GUI_V_1.0.3.py))**:
  - Threaded search execution with `queue.Queue` polling so the interface remains responsive and cancellable (**Stop** button) during long searches.
  - Dictionary dropdown, file import, query options, clipboard copy, compressed footprint summary, and per-query decoded word counts.

## Project Structure

| File | Description |
| --- | --- |
| [PyAna-Engine_V_1.0.3.py](./PyAna-Engine_V_1.0.3.py) | Arithmetic-compressed anagram solver (`WordTree`, `ArithmeticDictionary`, `CompactNumericIndex`) and retained `PackedIntervalTree` |
| [PyAna-GUI_V_1.0.3.py](./PyAna-GUI_V_1.0.3.py) | Tkinter desktop GUI (`PyAnaApp`) |
| [PyAna-Wordlists_V_1.0.3.py](./PyAna-Wordlists_V_1.0.3.py) | Wordlist discovery, parsing, normalisation, and import helpers |
| [Wordlists/](./Wordlists/) | English starter dictionary |
| [test_pyana.py](./test_pyana.py) | Solver, arithmetic codec, 1 MiB budget, GUI, dictionary, and K10 export tests |
| [benchmark_pyana.py](./benchmark_pyana.py) | Compare the object trie, packed intervals, literal arithmetic coding, whole-word search, and optional CUDA+AC search |
| [benchmarks/](./benchmarks/) | Frozen 18,000-word sample, CUDA runner, C++ arithmetic decoder (`arithmetic_codec.h`), and UNIHIKER K10 firmware |
| [References/](./References/) | Wordlist citation and benchmark results |

Optional benchmark dictionary SHA-256 (original bytes)

`2da4230834ac13f90972411376b7d41ca193f6ed006c2cfc44d24d41c7032b39`

## Quick Start

Requires **Python 3.11+** with standard-library `tkinter` (no third-party runtime dependencies).

### Launch the GUI

```bash
python PyAna-GUI_V_1.0.3.py
```

The selector beside the mask field switches between **Word pattern** and **Checking letters**. For `catdog`, the pattern `d__ c__` asks for two three-letter words. Checking letters `d..c..` also allows a single six-letter entry if the dictionary contains one. In this mode every space, including a leading or trailing space, counts as a blank. Use one position per input letter, ignoring spaces in the original clue.

### Run the Test Suite

```bash
python -m pytest -v test_pyana.py
```

### Programmatic Usage

Because the module filenames contain hyphens and version numbers, import them with `importlib.util` (registering the module in `sys.modules` before calling `exec_module`):

```python
import importlib.util
import sys
from pathlib import Path


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, Path(filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


engine = load_module("pyana_engine", "PyAna-Engine_V_1.0.3.py")
wordlists = load_module("pyana_wordlists", "PyAna-Wordlists_V_1.0.3.py")

_, words = wordlists.load_default_wordlist()
tree = engine.WordTree(words)

result = tree.find_anagrams(
    "I am Lord Voldemort",
    word_lengths="3, 7, 6",
    time_limit=12.0,
)
print(result.format_text())
# tom marvolo riddle

print(tree.find_anagrams("astronomer", checking_letters="mo.ns....r").format_text())
# moon starer
```

### Literal arithmetic coding vs. packed rank intervals

Phil specified direct arithmetic compression and selective answer decompression using Wikipedia's *Arithmetic coding* specification ([Wikipedia article](https://en.wikipedia.org/wiki/Arithmetic_coding)):

1. **Arithmetic encode** the dictionary spellings (`ArithmeticDictionary`) using a static 0th- or 1st-order byte probability model with 32-bit interval renormalization and shortest-dyadic termination, packing all words into a contiguous bitstream with 64-word block bit checkpoints.
2. **Match numerically** over `CompactNumericIndex` (3-letter prefix buckets + base-128 varint frequency-ordered prime tails) to find winning 0-based word IDs without decompressing candidate words.
3. **Arithmetic decode** only the winning word IDs back into exact UTF-8 spellings.

Earlier `1.0.1` and `1.0.2` builds instead implemented a uniform-mass cumulative rank-interval trie derived from an AI misinterpretation. That rank-returning search structure is retained under its accurate name, `engine.PackedIntervalTree` (`backend="packed_intervals"`), as a benchmark baseline and device index for CUDA and K10 rank search.

```python
result = engine.solve_anagrams("astronomer", words, word_lengths=(4, 6))
packed_result = engine.solve_anagrams(
    "astronomer", words, word_lengths=(4, 6), backend="packed_intervals"
)
```

## Adding Dictionaries

Place a UTF-8 wordlist or Hunspell `.dic` file into [Wordlists/](./Wordlists), or click **Import File...** in the GUI. Put one word per line. Lines beginning with `#` or `;` are comments. The reader accepts a UTF-8 byte order mark.

For backend tests with an accented wordlist, pass `fold_accents=True` to the Python wordlist loader and the solver.

PyAna starts with `english_starter`. Download `longest_to_shortest.txt` from the upstream repository into `Wordlists/` for the 109,170-word test. Select `longest_to_shortest` in the dropdown to use Nathan Long's larger list. [Starter list](./Wordlists/english_starter.txt) · [Upstream repository](https://github.com/nathanl/anagram_wordlists) · [BibTeX citation](./References/nathanl_anagram_wordlists_2016.bib)

## Benchmarks

On the Ryzen 7 5700X, literal arithmetic compression + compact numeric search keys (`WordTree`) brings **all 109,170 words of Nathan Long's dictionary — and all 115,806 words of full CMUdict — inside Andy's historical 1 MiB budget**, in both raw payload bytes and retained Python `tracemalloc` memory:

| Dictionary | Plain UTF-8 | Packed intervals (`1.0.2`) | Arithmetic dict | Numeric keys | **Combined (`WordTree`)** | **Python retained** |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Starter, 1,112 | 6,599 B | 14,565 B | 4,877 B | 9,402 B | **14,279 B (13.9 KiB)** | **16.0 KiB** |
| CMUdict sample, 18,000 | 151,352 B | 310,075 B | 93,431 B | 79,235 B | **172,666 B (168.6 KiB)** | **171.4 KiB** |
| Nathan Long, 109,170 | 1,042,901 B | 2,429,927 B | 600,344 B | 389,163 B | **989,507 B (966.3 KiB)** | **969.4 KiB** |
| Full CMUdict, 115,806 | 1,039,573 B | 2,525,250 B | 593,121 B | 367,957 B | **961,078 B (938.6 KiB)** | **942.9 KiB** |

All 244,088 dictionary entries round-tripped identically through the arithmetic decoder, unsuccessful queries (`qzxjqz`) decoded **0** spellings, and all five methods agreed on all 24 benchmark comparisons. Below are the five-run medians for unrestricted `astronomer`; `CUDA+AC` copies 1-based word IDs from the RTX 5060 Ti and arithmetic-decodes them on the host without keeping an uncompressed word list. [Full measurements and protocol](./References/AI_analysis/PyAna_Arithmetic_Coding_Results.md)

| Dictionary | Answers | Words decoded | Object trie | Packed intervals | **Arithmetic coded** | Whole-word products | **CUDA+AC** |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Starter, 1,112 | 51 | 45 | 6.518 ms | 14.242 ms | **1.511 ms** | 1.471 ms | **1.290 ms** |
| CMUdict sample, 18,000 | 98 | 86 | 14.459 ms | 35.737 ms | **3.262 ms** | 5.166 ms | **2.257 ms** |
| Nathan Long, 109,170 | 2,203 | 407 | 87.482 ms | 172.807 ms | **30.563 ms** | 117.487 ms | **10.337 ms** |
| Full CMUdict, 115,806 | 26,058 | 865 | 838.200 ms | 1,419.503 ms | **232.776 ms** | 2,065.893 ms | **65.929 ms** |

### Run the same six clues anywhere

The [frozen sample](./benchmarks/cmudict-18000.txt.gz) uses seed `20261211` and the CMUdict file distributed with SpeechRecognition. Its sorted word hash matches the original workstation benchmark. [CMUdict](https://github.com/cmusphinx/cmudict) · [Source licence](./benchmarks/CMUdict-LICENSE.txt)

Running `python benchmark_pyana.py` prints the report to the terminal and leaves the [results log](./References/AI_analysis/PyAna_Arithmetic_Coding_Results.md) untouched. Only `--append` writes to that log. It adds the completed run after the existing results.

```bash
python benchmark_pyana.py --sample-only
```

The default workload uses the starter list and looks for the raw pronunciation dictionary shipped with SpeechRecognition to regenerate the sample and run full CMUdict. Supply the raw file with `--cmudict PATH`. Without that file it uses the starter and frozen sample.

### Parallel search on the GPU

The optional `--gpu` experiment requires an NVIDIA CUDA device and [CuPy](https://docs.cupy.dev/en/stable/install.html). It partitions the six ASCII benchmark queries by the first five input positions consumed over the packed rank index and arithmetic-decodes the returned ranks on the host via `ArithmeticDictionary`. Use `--gpu-split 3` or `--gpu-split 4` to compare shallower splits.

```bash
python benchmark_pyana.py --gpu --append
python benchmark_pyana.py --gpu --append --wordlist Wordlists/longest_to_shortest.txt
```

### UNIHIKER K10 & Native C++ Arithmetic Decoding

Generate the sample header (embedding both the packed rank-search arrays and the `93,431`-byte arithmetic-compressed dictionary) and build the [sketch](./benchmarks/K10/K10.ino) with [PlatformIO for the K10](https://www.unihiker.com/wiki/K10/GettingStarted/gettingstarted_platformio/) or host `g++`:

```bash
python benchmark_pyana.py --export-k10
g++ -std=c++17 -O3 -Wall -Wextra -pedantic -x c++ benchmarks/K10/K10.ino -o pyana-host
pio run --project-dir benchmarks
```

The C++ harness verifies every ordered rank row against the Python trie and decodes every winning rank row into exact spellings through [arithmetic_codec.h](./benchmarks/K10/arithmetic_codec.h) (`0.003 ms` to decode all 15 rows of constrained `astronomer`, `0.025 ms` for all 98 unrestricted rows, and `0.000 ms` on `qzxjqz`). [Native comparison and build figures](./References/AI_analysis/PyAna_Arithmetic_Coding_Results.md#k10-build-and-native-comparison)

### Earlier EPYC benchmark

An external benchmark and `tracemalloc` profile (measured on a Linux VM slice of an AMD EPYC 9V74 under Python 3.13.5) tested PyAna `V1.0.0` (object trie) against a 1,112-word starter dictionary and a 117,198-word filtered CMU pronunciation dictionary:

- **Starter dictionary (1,112 words)**: 2,889 trie nodes, **729 KiB** retained trie memory, sub-millisecond single/constrained searches (`0.21 ms` constrained `"astronomer"`).
- **Large dictionary (117,198 words)**: 278,738 trie nodes, **71.5 MiB** retained trie memory, `1.93 ms` constrained `"astronomer"`, `2.52 ms` `"listen"`, and `854 ms` to enumerate all 28,741 unique multi-word anagrams of `"astronomer"`.
- **Correctness vs. reference solvers**: 100% unique word-set agreement across tested unrestricted inputs compared with `anagramgen`, while avoiding duplicate word-set emissions and running 5.4×–59.1× faster than whole-word recursive permutation search (`Anagrams Generator`) on the 117k dictionary.
