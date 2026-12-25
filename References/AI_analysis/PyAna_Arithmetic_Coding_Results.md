# PyAna arithmetic-coding experiment

[PyAna 1.0.2 results](#pyana-102-results) ? [K10 build and native comparison](#k10-build-and-native-comparison) ? [Reproduction commands](../../README.md#benchmarks)

## Original single-letter index

The prototype assigns each dictionary word one unit of mass, beginning at `[0, N)`. At each prefix, a cumulative frequency table splits the interval into consecutive letter intervals. A word that ends at the prefix occupies the first unit of that interval. For a parent starting at `L` and cumulative counts `c₀` and `c₁`, the next interval is `[L + c₀, L + c₁)`. The unit interval at a word ending yields its lexical rank. PyAna searches these intervals in place. It recovers the spelling from the letters traversed and looks up display overrides such as capitalisation by rank. The idea comes from the [source conversation](ChatGPT_Reacting-to-Solver-Build_20261211-0944.json).

The trie and interval backends share PyAna's search and pruning. The whole-word baseline represents each letter with a distinct prime, filters whole words by divisibility and recursively divides out candidate words. Each timing covers the complete query and result list, including candidate preparation. The same dictionary and unique word-set output are used across all three methods.

Build and search times are medians of 5 runs on AMD Ryzen 7 5700X 8-Core Processor, Windows 10.0.26200, Python 3.11.6. A separate `tracemalloc` run measures retained dictionary allocations and peak build allocations, including dictionary-owned spellings. Interpreter memory, benchmark input, and search results are outside those memory figures.

The larger runs use the snapshot in `pronounciation-dictionary.dict` (raw SHA-256 `ce3bfa364e390b7e48a7483d350a48d9f161127f68428b9c6f9672811fc1134f`). The filter keeps unique ASCII alphabetic words containing `a`, `e`, `i`, `o` or `u`, merging alternate pronunciations. [Carnegie Mellon Pronouncing Dictionary](https://github.com/cmusphinx/cmudict)

The 18,000-word run uses seed `20261211` and retains the available clue anchors `astronomer, enlist, listen, moon, silent, starer, tinsel`.

## Bundled starter (1,112 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `94b39c563c1394d07ed153877efea3e9f54e667df658e83cda763c848f2604c0`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| PyAna trie | 1.99 | 740.1 | 868.8 |
| Arithmetic intervals | 2.08 | 21.9 | 367.4 |
| Whole-word products | 0.98 | 172.7 | 301.8 |

The trie retained **33.8 times as much dictionary memory** as the interval index. The index's four arrays account for 19.8 KiB of the measured total.

| Phrase | Word lengths | Solutions | Trie (ms) | Intervals (ms) | Whole-word (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| `listen` | 6 | 4 | 0.064 | 0.126 | 0.067 |
| `listen` | Any | 4 | 0.216 | 0.435 | 0.100 |
| `astronomer` | 4, 6 | 1 | 0.736 | 1.341 | 0.109 |
| `astronomer` | Any | 51 | 6.952 | 13.351 | 1.501 |
| `dormitory` | Any | 2 | 0.660 | 1.251 | 0.142 |
| `qzxjqz` | Any | 0 | 0.025 | 0.034 | 0.073 |

## CMUdict sample (18,000 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `8022156a431cc0642849d70ad5ecfa1fba6b5fbbee576d6207c10110e07a15a2`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| PyAna trie | 73.04 | 17,073.5 | 19,190.7 |
| Arithmetic intervals | 48.46 | 587.7 | 6,348.7 |
| Whole-word products | 20.14 | 2,857.8 | 4,975.5 |

The trie retained **29.0 times as much dictionary memory** as the interval index. The index's four arrays account for 573.9 KiB of the measured total.

| Phrase | Word lengths | Solutions | Trie (ms) | Intervals (ms) | Whole-word (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 0.205 | 0.352 | 0.847 |
| `listen` | Any | 5 | 0.374 | 0.625 | 0.852 |
| `astronomer` | 4, 6 | 15 | 3.723 | 7.884 | 0.952 |
| `astronomer` | Any | 98 | 17.580 | 39.308 | 5.100 |
| `dormitory` | Any | 1 | 0.707 | 1.683 | 1.340 |
| `qzxjqz` | Any | 0 | 0.039 | 0.055 | 0.820 |

## CMUdict full (115,806 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `33440e108f5b31775d976c45f4e01cc9a7f87e0cc547b4ec647cdc1e4a3418e4`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| PyAna trie | 602.30 | 73,343.4 | 86,961.4 |
| Arithmetic intervals | 265.26 | 3,637.5 | 35,527.8 |
| Whole-word products | 155.00 | 18,409.2 | 32,027.6 |

The trie retained **20.2 times as much dictionary memory** as the interval index. The index's four arrays account for 3,500.4 KiB of the measured total.

| Phrase | Word lengths | Solutions | Trie (ms) | Intervals (ms) | Whole-word (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| `listen` | 6 | 6 | 0.407 | 0.636 | 4.470 |
| `listen` | Any | 79 | 2.330 | 4.607 | 6.807 |
| `astronomer` | 4, 6 | 497 | 41.862 | 89.354 | 11.618 |
| `astronomer` | Any | 26,058 | 882.079 | 1,624.488 | 1,914.604 |
| `dormitory` | Any | 385 | 29.875 | 60.721 | 19.130 |
| `qzxjqz` | Any | 0 | 0.046 | 0.064 | 5.721 |

All three methods agreed on the complete result lists across all 18 comparisons. The trie and interval search also matched in emission order and recursive state count.

## Deterministic path probe

A prefix with one letter branch and no end-of-word branch passes its entire interval to that child. An in-memory prototype combined these steps into edges labelled with multiple letters. The figures below count packed array bytes. [Arithmetic coding reference](../Arithmetic%20coding.md)

| Dictionary | Original arrays (KiB) | Combined paths (KiB) |
| --- | ---: | ---: |
| 1,112 words | 19.8 | 14.2 |
| 18,000 words | 573.9 | 302.8 |
| 115,806 words | 3,500.4 | 2,466.1 |

The prototype preserved every lexical word rank and the ordered answers in all 18 benchmark comparisons. On the 18,000-word sample, the unrestricted `astronomer` search made 10,858 recursive calls, down from 13,034. Integration results and outstanding on-device memory measurements are listed in the [project TODO](../../TODO.md#cross-platform-benchmarks).

## Reproduce

Run `python benchmark_pyana.py --append` to add a benchmark run to this log. The runner uses the starter list and looks for the CMU dictionary bundled with SpeechRecognition. Add `--cmudict PATH` to supply the raw pronunciation file explicitly, or use `--wordlist PATH` to test a single ASCII wordlist. The command exercises the trie, interval and whole-word backends from the workstation benchmark.

PyAna 1.0.1 used this single-letter interval index for `WordTree` and `solve_anagrams`. The benchmark harness provides the original object-trie baseline.

---

## Nathan Long wordlist benchmark

This run repeats the same six queries and measurement protocol with the local copy of Nathan Long's `longest_to_shortest.txt`. [Upstream repository](https://github.com/nathanl/anagram_wordlists) · [BibTeX citation](../nathanl_anagram_wordlists_2016.bib)

Build and search times are medians of 5 runs on AMD Ryzen 7 5700X 8-Core Processor, Windows 10.0.26200, Python 3.11.6. A separate `tracemalloc` run measures retained dictionary allocations and peak build allocations, including dictionary-owned spellings. Interpreter memory, benchmark input, and search results are outside those memory figures.

PyAna loaded `longest_to_shortest.txt` through its wordlist reader (raw SHA-256 `2da4230834ac13f90972411376b7d41ca193f6ed006c2cfc44d24d41c7032b39`).

### longest_to_shortest (109,170 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `9e9194d5a9f866b1fa86822cc14dbc3b7db8e5c889aecf690a5d3fc572f09e61`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| PyAna trie | 632.62 | 67,347.4 | 80,307.0 |
| Arithmetic intervals | 301.07 | 3,222.1 | 31,330.5 |
| Whole-word products | 165.98 | 17,522.6 | 30,482.6 |

The trie retained **20.9 times as much dictionary memory** as the interval index. The index's four arrays account for 3,174.4 KiB of the measured total.

| Phrase | Word lengths | Solutions | Trie (ms) | Intervals (ms) | Whole-word (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 0.344 | 0.469 | 4.027 |
| `listen` | Any | 12 | 0.741 | 1.442 | 4.405 |
| `astronomer` | 4, 6 | 116 | 15.614 | 33.421 | 5.985 |
| `astronomer` | Any | 2,203 | 100.658 | 187.458 | 107.734 |
| `dormitory` | Any | 75 | 6.729 | 12.226 | 9.196 |
| `qzxjqz` | Any | 0 | 0.047 | 0.061 | 4.338 |

All three methods agreed on the complete result lists across all six comparisons. The trie and interval search also matched in emission order and recursive state count. Whole-word products had the shortest median for `astronomer` constrained to `(4, 6)`. The object trie had the shortest median in the other five cases.

The earlier full CMUdict run returned 26,058 unrestricted `astronomer` solutions. Counting entries whose letters fit inside the clue gives 439 candidates in Nathan Long's list and 892 in CMUdict. The counts for one- to three-letter candidates are 61 and 158 respectively.

### Reproduce this run

```bash
python benchmark_pyana.py --append --wordlist Wordlists/longest_to_shortest.txt
```

---

## Initial CUDA run with three positions

PyAna 1.0.2 development run on 11 December 2026. This used a three-position GPU split. The later five-position run also skips reading interval cuts for unavailable letters in the Python engine. Compare the CUDA columns to isolate the GPU change. Use `--gpu --gpu-split 3` to select this partition in the released runner.

AMD Ryzen 7 5700X, Windows 10.0.26200, Python 3.11.6. 16 logical CPUs visible, 49,152 MiB installed RAM.

Times are medians of 5 runs. A separate `tracemalloc` build measures dictionary allocations including display spellings. It excludes the input list, interpreter and results. Call counts include the root. Both Python searches skip continuations from terminal leaves.

The CUDA kernel divides each search by the first three input positions consumed. The device reuses the packed index. The query time includes clue transfer, kernel launches, copying ranks back, sorting and formatting all strings. Compilation and index upload are outside these timings. The device byte count excludes CUDA context, scratch and results. The host also keeps a rank-to-spelling list for CUDA output.

CMUdict source `pronounciation-dictionary.dict`, raw SHA-256 `ce3bfa364e390b7e48a7483d350a48d9f161127f68428b9c6f9672811fc1134f`. The filter keeps unique ASCII alphabetic words containing a, e, i, o or u.

The sample uses seed `20261211` and anchors `astronomer, enlist, listen, moon, silent, starer, tinsel`. Its vocabulary matches the frozen workstation sample.

### Bundled starter (1,112 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `94b39c563c1394d07ed153877efea3e9f54e667df658e83cda763c848f2604c0`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 2.24 | 740.1 | 868.8 |
| Packed paths | 2.05 | 17.1 | 339.0 |
| Whole-word products | 0.91 | 172.7 | 301.8 |

The trie retained **43.3 times as much dictionary memory** as the packed index. Its 1,459 nodes and edge labels use 14,565 payload bytes (14.2 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 14,565 index bytes took 1.162 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 4 | 43 | 28 | 0.115 | 0.201 | 0.082 | 0.421 |
| `listen` | Any | 4 | 158 | 120 | 0.322 | 0.651 | 0.132 | 0.440 |
| `astronomer` | 4, 6 | 1 | 507 | 442 | 0.627 | 1.847 | 0.133 | 0.544 |
| `astronomer` | Any | 51 | 5,541 | 4,399 | 7.444 | 21.379 | 1.662 | 1.318 |
| `dormitory` | Any | 2 | 547 | 430 | 0.723 | 1.885 | 0.182 | 0.627 |
| `qzxjqz` | Any | 0 | 4 | 2 | 0.051 | 0.061 | 0.099 | 0.419 |

### CMUdict sample (18,000 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `8022156a431cc0642849d70ad5ecfa1fba6b5fbbee576d6207c10110e07a15a2`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 120.00 | 17,073.5 | 19,190.7 |
| Packed paths | 56.05 | 313.5 | 5,406.4 |
| Whole-word products | 28.56 | 2,857.8 | 4,975.5 |

The trie retained **54.5 times as much dictionary memory** as the packed index. Its 24,477 nodes and edge labels use 310,075 payload bytes (302.8 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 310,075 index bytes took 0.594 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 100 | 85 | 0.304 | 0.600 | 0.945 | 0.480 |
| `listen` | Any | 5 | 195 | 174 | 0.552 | 1.052 | 1.071 | 0.559 |
| `astronomer` | 4, 6 | 15 | 2,559 | 2,239 | 4.101 | 11.448 | 1.470 | 0.955 |
| `astronomer` | Any | 98 | 12,358 | 10,182 | 17.908 | 50.154 | 6.309 | 3.258 |
| `dormitory` | Any | 1 | 520 | 386 | 1.003 | 2.024 | 2.177 | 0.700 |
| `qzxjqz` | Any | 0 | 5 | 5 | 0.061 | 0.084 | 1.080 | 0.432 |

### CMUdict full (115,806 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `33440e108f5b31775d976c45f4e01cc9a7f87e0cc547b4ec647cdc1e4a3418e4`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 973.27 | 73,343.4 | 86,961.4 |
| Packed paths | 332.61 | 2,584.5 | 32,378.5 |
| Whole-word products | 189.32 | 18,409.2 | 32,027.6 |

The trie retained **28.4 times as much dictionary memory** as the packed index. Its 140,595 nodes and edge labels use 2,525,250 payload bytes (2,466.1 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 2,525,250 index bytes took 1.288 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 6 | 209 | 168 | 0.556 | 0.931 | 6.167 | 0.593 |
| `listen` | Any | 79 | 1,242 | 1,184 | 2.937 | 6.362 | 8.657 | 0.996 |
| `astronomer` | 4, 6 | 497 | 29,859 | 26,396 | 47.674 | 127.357 | 15.103 | 9.647 |
| `astronomer` | Any | 26,058 | 457,852 | 438,487 | 959.104 | 2,155.362 | 2,603.241 | 206.334 |
| `dormitory` | Any | 385 | 18,014 | 16,818 | 35.360 | 81.526 | 27.095 | 13.984 |
| `qzxjqz` | Any | 0 | 5 | 5 | 0.068 | 0.098 | 7.534 | 0.415 |

All 134,918 lexical ranks and display spellings matched. Across 18 queries, the packed CPU and CUDA searches matched the trie in answer order and the whole-word search agreed on the complete answers.

---

## Initial CUDA run on Nathan Long's list with three positions

AMD Ryzen 7 5700X, Windows 10.0.26200, Python 3.11.6. 16 logical CPUs visible, 49,152 MiB installed RAM.

Times are medians of 5 runs. A separate `tracemalloc` build measures dictionary allocations including display spellings. It excludes the input list, interpreter and results. Call counts include the root. Both Python searches skip continuations from terminal leaves.

The CUDA kernel divides each search by the first three input positions consumed. The device reuses the packed index. The query time includes clue transfer, kernel launches, copying ranks back, sorting and formatting all strings. Compilation and index upload are outside these timings. The device byte count excludes CUDA context, scratch and results. The host also keeps a rank-to-spelling list for CUDA output.

PyAna loaded `longest_to_shortest.txt` (raw SHA-256 `2da4230834ac13f90972411376b7d41ca193f6ed006c2cfc44d24d41c7032b39`).

### longest_to_shortest (109,170 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `9e9194d5a9f866b1fa86822cc14dbc3b7db8e5c889aecf690a5d3fc572f09e61`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 681.95 | 67,347.4 | 80,307.0 |
| Packed paths | 300.23 | 2,423.1 | 29,947.4 |
| Whole-word products | 162.31 | 17,522.6 | 30,482.6 |

The trie retained **27.8 times as much dictionary memory** as the packed index. Its 136,242 nodes and edge labels use 2,429,927 payload bytes (2,373.0 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 2,429,927 index bytes took 1.438 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 145 | 125 | 0.377 | 0.680 | 5.207 | 0.484 |
| `listen` | Any | 12 | 412 | 378 | 0.757 | 2.031 | 6.034 | 0.684 |
| `astronomer` | 4, 6 | 116 | 12,351 | 10,706 | 18.840 | 49.540 | 8.194 | 2.843 |
| `astronomer` | Any | 2,203 | 60,310 | 56,020 | 105.927 | 277.520 | 147.666 | 19.306 |
| `dormitory` | Any | 75 | 4,620 | 4,161 | 8.382 | 18.647 | 11.633 | 1.717 |
| `qzxjqz` | Any | 0 | 5 | 5 | 0.066 | 0.078 | 5.971 | 0.396 |

All 109,170 lexical ranks and display spellings matched. Across 6 queries, the packed CPU and CUDA searches matched the trie in answer order and the whole-word search agreed on the complete answers.

---

## PyAna 1.0.2 results

On 11 December 2026 the RTX 5060 Ti and Ryzen 7 5700X completed the four-dictionary comparison. For unrestricted `astronomer`, dividing the CUDA search by five input positions brought the median from 3.258 to 1.338 ms on the 18,000-word sample, and from 206.334 to 70.839 ms on the full CMUdict list. For the empty-result clue `qzxjqz` the CPU trie finished faster on all four dictionaries.

On the sample, packed paths reduced retained dictionary memory from 587.7 to 313.5 KiB (46.7%). The payload itself fell from 573.9 to 302.8 KiB. The original unrestricted `astronomer` run made 13,034 calls. Skipping leaf continuations saved 676 calls on both Python backends. Packing unchanged intervals saved a further 2,176 calls, leaving 10,182. The 98 ordered results were unchanged.

Use `python benchmark_pyana.py --gpu --append` with the raw dictionary below. The Nathan Long run uses `python benchmark_pyana.py --gpu --append --wordlist Wordlists/longest_to_shortest.txt`. For the sample alone use `--sample-only` with the [bundled vocabulary](../../benchmarks/cmudict-18000.txt.gz) and [CMUdict licence](../../benchmarks/CMUdict-LICENSE.txt).

### Ryzen 7 5700X and RTX 5060 Ti

Windows 10.0.26200, Python 3.11.6. 16 logical CPUs visible, 49,152 MiB installed RAM.

Times are medians of 5 runs. A separate `tracemalloc` build measures dictionary allocations including display spellings. It excludes the input list, interpreter and results. Call counts include the root. Both Python searches skip continuations from terminal leaves.

The CUDA kernel divides each search by the first 5 input positions consumed. The device reuses the packed index. The query time includes clue transfer, kernel launches, copying ranks back, sorting and formatting all strings. Compilation and index upload are outside these timings. The device byte count excludes CUDA context, scratch and results. The host also keeps a rank-to-spelling list for CUDA output.

CMUdict source `pronounciation-dictionary.dict`, raw SHA-256 `ce3bfa364e390b7e48a7483d350a48d9f161127f68428b9c6f9672811fc1134f`. The filter keeps unique ASCII alphabetic words containing a, e, i, o or u.

The sample uses seed `20261211` and anchors `astronomer, enlist, listen, moon, silent, starer, tinsel`. Its vocabulary matches the frozen workstation sample.

### Bundled starter (1,112 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `94b39c563c1394d07ed153877efea3e9f54e667df658e83cda763c848f2604c0`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 2.12 | 740.1 | 868.8 |
| Packed paths | 1.91 | 17.1 | 339.0 |
| Whole-word products | 0.93 | 172.7 | 301.8 |

The trie retained **43.3 times as much dictionary memory** as the packed index. Its 1,459 nodes and edge labels use 14,565 payload bytes (14.2 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 14,565 index bytes took 1.294 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 4 | 43 | 28 | 0.142 | 0.211 | 0.087 | 0.429 |
| `listen` | Any | 4 | 158 | 120 | 0.285 | 0.568 | 0.117 | 0.436 |
| `astronomer` | 4, 6 | 1 | 507 | 442 | 0.771 | 1.954 | 0.152 | 0.564 |
| `astronomer` | Any | 51 | 5,541 | 4,399 | 8.716 | 17.845 | 2.092 | 0.976 |
| `dormitory` | Any | 2 | 547 | 430 | 0.926 | 2.143 | 0.180 | 0.593 |
| `qzxjqz` | Any | 0 | 4 | 2 | 0.056 | 0.067 | 0.088 | 0.366 |

### CMUdict sample (18,000 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `8022156a431cc0642849d70ad5ecfa1fba6b5fbbee576d6207c10110e07a15a2`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 110.31 | 17,073.5 | 19,190.7 |
| Packed paths | 51.35 | 313.5 | 5,406.4 |
| Whole-word products | 29.89 | 2,857.8 | 4,975.5 |

The trie retained **54.5 times as much dictionary memory** as the packed index. Its 24,477 nodes and edge labels use 310,075 payload bytes (302.8 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 310,075 index bytes took 0.688 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 100 | 85 | 0.244 | 0.549 | 0.874 | 0.450 |
| `listen` | Any | 5 | 195 | 174 | 0.355 | 0.770 | 1.124 | 0.502 |
| `astronomer` | 4, 6 | 15 | 2,559 | 2,239 | 3.762 | 10.399 | 1.190 | 0.709 |
| `astronomer` | Any | 98 | 12,358 | 10,182 | 17.036 | 39.991 | 6.425 | 1.338 |
| `dormitory` | Any | 1 | 520 | 386 | 0.790 | 1.961 | 1.833 | 0.628 |
| `qzxjqz` | Any | 0 | 5 | 5 | 0.049 | 0.068 | 1.212 | 0.418 |

### CMUdict full (115,806 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `33440e108f5b31775d976c45f4e01cc9a7f87e0cc547b4ec647cdc1e4a3418e4`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 876.83 | 73,343.4 | 86,961.4 |
| Packed paths | 302.87 | 2,584.5 | 32,378.5 |
| Whole-word products | 169.79 | 18,409.2 | 32,027.6 |

The trie retained **28.4 times as much dictionary memory** as the packed index. Its 140,595 nodes and edge labels use 2,525,250 payload bytes (2,466.1 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 2,525,250 index bytes took 1.543 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 6 | 209 | 168 | 0.508 | 1.023 | 6.127 | 0.502 |
| `listen` | Any | 79 | 1,242 | 1,184 | 2.293 | 4.838 | 8.473 | 0.757 |
| `astronomer` | 4, 6 | 497 | 29,859 | 26,396 | 50.244 | 108.330 | 16.016 | 2.216 |
| `astronomer` | Any | 26,058 | 457,852 | 438,487 | 915.725 | 1,732.457 | 2,505.818 | 70.839 |
| `dormitory` | Any | 385 | 18,014 | 16,818 | 35.255 | 62.544 | 23.993 | 4.186 |
| `qzxjqz` | Any | 0 | 5 | 5 | 0.061 | 0.074 | 7.607 | 0.408 |

All 134,918 lexical ranks and display spellings matched. Across 18 queries, the packed CPU and CUDA searches matched the trie in answer order and the whole-word search agreed on the complete answers.

---

## PyAna 1.0.2 on Nathan Long's list with the Ryzen 7 5700X and RTX 5060 Ti

Windows 10.0.26200, Python 3.11.6. 16 logical CPUs visible, 49,152 MiB installed RAM.

Times are medians of 5 runs. A separate `tracemalloc` build measures dictionary allocations including display spellings. It excludes the input list, interpreter and results. Call counts include the root. Both Python searches skip continuations from terminal leaves.

The CUDA kernel divides each search by the first 5 input positions consumed. The device reuses the packed index. The query time includes clue transfer, kernel launches, copying ranks back, sorting and formatting all strings. Compilation and index upload are outside these timings. The device byte count excludes CUDA context, scratch and results. The host also keeps a rank-to-spelling list for CUDA output.

PyAna loaded `longest_to_shortest.txt` (raw SHA-256 `2da4230834ac13f90972411376b7d41ca193f6ed006c2cfc44d24d41c7032b39`).

### longest_to_shortest (109,170 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `9e9194d5a9f866b1fa86822cc14dbc3b7db8e5c889aecf690a5d3fc572f09e61`.

| Method | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: |
| Object trie | 718.95 | 67,347.4 | 80,307.0 |
| Packed paths | 306.74 | 2,423.1 | 29,947.4 |
| Whole-word products | 172.49 | 17,522.6 | 30,482.6 |

The trie retained **27.8 times as much dictionary memory** as the packed index. Its 136,242 nodes and edge labels use 2,429,927 payload bytes (2,373.0 KiB).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 2,429,927 index bytes took 2.671 ms.

| Phrase | Lengths | Answers | Trie calls | Packed calls | Trie (ms) | Packed (ms) | Products (ms) | CUDA (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 145 | 125 | 0.411 | 0.700 | 5.414 | 0.520 |
| `listen` | Any | 12 | 412 | 378 | 0.943 | 1.633 | 5.828 | 0.617 |
| `astronomer` | 4, 6 | 116 | 12,351 | 10,706 | 17.763 | 43.051 | 8.163 | 0.908 |
| `astronomer` | Any | 2,203 | 60,310 | 56,020 | 115.554 | 243.291 | 156.928 | 7.512 |
| `dormitory` | Any | 75 | 4,620 | 4,161 | 6.844 | 16.229 | 12.673 | 0.983 |
| `qzxjqz` | Any | 0 | 5 | 5 | 0.072 | 0.075 | 5.599 | 0.437 |

All 109,170 lexical ranks and display spellings matched. Across 6 queries, the packed CPU and CUDA searches matched the trie in answer order and the whole-word search agreed on the complete answers.

---

## K10 build and native comparison

The [K10 sketch](../../benchmarks/K10/K10.ino) and [CuPy experiment](../../benchmarks/native.py) use the same [C++ search](../../benchmarks/K10/packed_search.h) over the six packed arrays. Both target the six benchmark queries. Each output row stores ten one-based word ranks with zero padding. The CPU compares them against all of the Python trie's ordered ranks. The CUDA runner orders the returned ranks and decodes the text on the host.

### Ryzen 7 5700X host run

Compiled with GCC 14.2.0 under Windows. Medians of five searches, returning rank rows. The checks run after each timed search. These native timings end before string generation. The Python and CUDA comparison above includes string generation.

| Phrase | Lengths | Answers | Copied index (ms) | Direct index (ms) |
| --- | --- | ---: | ---: | ---: |
| `listen` | 6 | 5 | 0.0033 | 0.0027 |
| `listen` | Any | 5 | 0.0056 | 0.0056 |
| `astronomer` | 4, 6 | 15 | 0.0853 | 0.0876 |
| `astronomer` | Any | 98 | 0.4834 | 0.4849 |
| `dormitory` | Any | 1 | 0.0144 | 0.0143 |
| `qzxjqz` | Any | 0 | 0.0003 | 0.0002 |

The median copy took 0.0815 ms. Both modes matched every ordered rank. Reading directly uses the same constant arrays in the workstation executable that the firmware places in flash.

| Solver allocation | Copied index (bytes) | Direct index (bytes) |
| --- | ---: | ---: |
| Dictionary copy | 310,075 | 0 |
| Explicit search stack, chosen ranks and letter positions | 628 | 628 |
| 98 result rows | 1,960 | 1,960 |
| **Total requested** | **312,663** | **2,588** |

The prebuilt 310,075-byte index remains in the program image in both cases. The allocation totals exclude the executable, expected answers in the image, allocator overhead, ordinary call stack and operating environment.

```bash
python benchmark_pyana.py --export-k10
g++ -std=c++17 -O3 -Wall -Wextra -pedantic -x c++ benchmarks/K10/K10.ino -o pyana-host
```

### ESP32-S3 build

The [UNIHIKER K10 specification](https://www.unihiker.com/wiki/K10/HardwareReference/hardwarereference_specs/) lists 512 KB internal SRAM and 8 MB PSRAM. The [board package](https://www.unihiker.com/wiki/K10/GettingStarted/gettingstarted_platformio/) reports a 327,680-byte RAM region and a 5,242,880-byte application partition for this build. PlatformIO compiled and linked the sketch for `unihiker_k10` with platform 6.12.0 (508e318), framework 3.20017.241212 (9fabfd6), and Xtensa GCC 8.4.0. Its size report gave **19,332 bytes of static RAM** and **562,489 bytes of application flash**. Heap allocations occur at runtime.

The sketch uses [capability-specific allocations](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/mem_alloc.html) for all solver blocks. It attempts internal SRAM, direct flash reads with SRAM workspace, and PSRAM capped at 1 MiB and 8 MiB. All runs load a prebuilt dictionary. Allocation failures, free heap, largest block, heap delta and [minimum free task stack](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/freertos_idf.html) are reported over USB serial. [Physical K10 measurements remain open](../../TODO.md#runs-that-need-the-target-hardware).

---

## PyAna 1.0.3 (literal arithmetic coding) on AMD Ryzen 7 5700X 8-Core Processor with CUDA split at 5

Windows 10.0.26200, Python 3.11.6. 16 logical CPUs visible.

Times are medians of 5 runs. A separate `tracemalloc` build measures retained dictionary allocations and peak construction allocations, excluding the input list, interpreter and results. `Arithmetic coded` keeps all spellings arithmetic-encoded in memory, searches separate numeric keys, and arithmetic-decodes only winning word IDs (0 spellings decoded on unsuccessful queries).

The CUDA kernel divides each search by the first 5 input positions consumed over the packed rank index and returns 1-based word IDs, which the host decodes directly through `ArithmeticDictionary` (without keeping an uncompressed word list).

CMUdict source `pronounciation-dictionary.dict`, raw SHA-256 `ce3bfa364e390b7e48a7483d350a48d9f161127f68428b9c6f9672811fc1134f`. The filter keeps unique ASCII alphabetic words containing a, e, i, o or u.

The sample uses seed `20261211` and anchors `astronomer, enlist, listen, moon, silent, starer, tinsel`. Its vocabulary matches the frozen workstation sample.

### Bundled starter (1,112 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `94b39c563c1394d07ed153877efea3e9f54e667df658e83cda763c848f2604c0`.

| Method | Payload (KiB) | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Object trie | — | 2.20 | 740.1 | 868.8 |
| Packed intervals | 14.2 | 1.96 | 17.1 | 339.0 |
| Arithmetic coded | 13.9 | 11.24 | 16.0 | 270.6 |
| Whole-word products | — | 0.95 | 172.7 | 301.8 |

Arithmetic-compressed dictionary `4,877` B (`4.8` KiB) + numeric search keys `9,402` B (`9.2` KiB) = **`14,279` B (`13.9` KiB)** combined (`2.0%` smaller than the `14,565` B packed-interval arrays; **`46.2×` smaller** in retained Python memory than the object trie, vs `43.3×` for packed intervals).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 14,565 index bytes took 0.941 ms; host keeps `4,877` B arithmetic-compressed dictionary (no uncompressed word list).

| Phrase | Lengths | Answers | Decoded | Trie (ms) | Packed (ms) | Arithmetic (ms) | Products (ms) | CUDA+AC (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 4 | 4 | 0.107 | 0.187 | 0.210 | 0.075 | 0.511 |
| `listen` | Any | 4 | 4 | 0.251 | 0.439 | 0.233 | 0.116 | 0.534 |
| `astronomer` | 4, 6 | 1 | 2 | 0.585 | 1.423 | 0.299 | 0.131 | 0.571 |
| `astronomer` | Any | 51 | 45 | 6.518 | 14.242 | 1.511 | 1.471 | 1.290 |
| `dormitory` | Any | 2 | 6 | 0.592 | 1.238 | 0.244 | 0.159 | 0.625 |
| `qzxjqz` | Any | 0 | 0 | 0.050 | 0.076 | 0.049 | 0.085 | 0.339 |

### CMUdict sample (18,000 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `8022156a431cc0642849d70ad5ecfa1fba6b5fbbee576d6207c10110e07a15a2`.

| Method | Payload (KiB) | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Object trie | — | 100.07 | 17,073.5 | 19,190.7 |
| Packed intervals | 302.8 | 42.67 | 313.5 | 5,406.4 |
| Arithmetic coded | 168.6 | 283.85 | 171.4 | 4,492.8 |
| Whole-word products | — | 26.59 | 2,857.8 | 4,975.5 |

Arithmetic-compressed dictionary `93,431` B (`91.2` KiB) + numeric search keys `79,235` B (`77.4` KiB) = **`172,666` B (`168.6` KiB)** combined (`44.3%` smaller than the `310,075` B packed-interval arrays; **`99.6×` smaller** in retained Python memory than the object trie, vs `54.5×` for packed intervals).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 310,075 index bytes took 0.520 ms; host keeps `93,431` B arithmetic-compressed dictionary (no uncompressed word list).

| Phrase | Lengths | Answers | Decoded | Trie (ms) | Packed (ms) | Arithmetic (ms) | Products (ms) | CUDA+AC (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 5 | 0.203 | 0.359 | 0.487 | 0.705 | 0.536 |
| `listen` | Any | 5 | 5 | 0.312 | 0.580 | 0.600 | 0.875 | 0.656 |
| `astronomer` | 4, 6 | 15 | 26 | 3.796 | 8.062 | 1.357 | 0.992 | 1.100 |
| `astronomer` | Any | 98 | 86 | 14.459 | 35.737 | 3.262 | 5.166 | 2.257 |
| `dormitory` | Any | 1 | 1 | 0.796 | 1.369 | 0.407 | 1.399 | 0.674 |
| `qzxjqz` | Any | 0 | 0 | 0.050 | 0.062 | 0.072 | 1.163 | 0.368 |

### CMUdict full (115,806 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `33440e108f5b31775d976c45f4e01cc9a7f87e0cc547b4ec647cdc1e4a3418e4`.

| Method | Payload (KiB) | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Object trie | — | 899.19 | 73,343.4 | 86,961.4 |
| Packed intervals | 2,466.1 | 244.52 | 2,584.5 | 32,378.5 |
| Arithmetic coded | 938.6 | 1,819.42 | 942.9 | 28,757.8 |
| Whole-word products | — | 153.72 | 18,409.2 | 32,027.6 |

Arithmetic-compressed dictionary `593,121` B (`579.2` KiB) + numeric search keys `367,957` B (`359.3` KiB) = **`961,078` B (`938.6` KiB)** combined (`61.9%` smaller than the `2,525,250` B packed-interval arrays; **`77.8×` smaller** in retained Python memory than the object trie, vs `28.4×` for packed intervals).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 2,525,250 index bytes took 1.284 ms; host keeps `593,121` B arithmetic-compressed dictionary (no uncompressed word list).

| Phrase | Lengths | Answers | Decoded | Trie (ms) | Packed (ms) | Arithmetic (ms) | Products (ms) | CUDA+AC (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 6 | 6 | 0.422 | 0.942 | 1.688 | 4.316 | 0.601 |
| `listen` | Any | 79 | 72 | 2.325 | 3.992 | 2.610 | 7.413 | 1.328 |
| `astronomer` | 4, 6 | 497 | 316 | 39.467 | 95.445 | 9.651 | 12.809 | 6.933 |
| `astronomer` | Any | 26,058 | 865 | 838.200 | 1,419.503 | 232.776 | 2,065.893 | 65.929 |
| `dormitory` | Any | 385 | 92 | 27.335 | 52.084 | 7.281 | 18.377 | 4.979 |
| `qzxjqz` | Any | 0 | 0 | 0.059 | 0.075 | 0.100 | 5.954 | 0.391 |

All 134,918 lexical ranks and arithmetic-decoded spellings round-tripped identically. Across 18 queries, packed-interval CPU, arithmetic-coded CPU and CUDA+AC searches matched the object trie in exact answer order and whole-word search agreed on the complete answer sets.

---

## PyAna 1.0.3 (literal arithmetic coding) on AMD Ryzen 7 5700X 8-Core Processor with CUDA split at 5

Windows 10.0.26200, Python 3.11.6. 16 logical CPUs visible.

Times are medians of 5 runs. A separate `tracemalloc` build measures retained dictionary allocations and peak construction allocations, excluding the input list, interpreter and results. `Arithmetic coded` keeps all spellings arithmetic-encoded in memory, searches separate numeric keys, and arithmetic-decodes only winning word IDs (0 spellings decoded on unsuccessful queries).

The CUDA kernel divides each search by the first 5 input positions consumed over the packed rank index and returns 1-based word IDs, which the host decodes directly through `ArithmeticDictionary` (without keeping an uncompressed word list).

PyAna loaded `longest_to_shortest.txt` (raw SHA-256 `2da4230834ac13f90972411376b7d41ca193f6ed006c2cfc44d24d41c7032b39`).

### longest_to_shortest (109,170 words)

Word list SHA-256 (sorted, newline-separated UTF-8) `9e9194d5a9f866b1fa86822cc14dbc3b7db8e5c889aecf690a5d3fc572f09e61`.

| Method | Payload (KiB) | Build (ms) | Retained (KiB) | Peak build (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Object trie | — | 706.33 | 67,347.4 | 80,307.0 |
| Packed intervals | 2,373.0 | 303.00 | 2,423.1 | 29,947.4 |
| Arithmetic coded | 966.3 | 1,887.89 | 969.4 | 27,386.2 |
| Whole-word products | — | 185.12 | 17,522.6 | 30,482.6 |

Arithmetic-compressed dictionary `600,344` B (`586.3` KiB) + numeric search keys `389,163` B (`380.0` KiB) = **`989,507` B (`966.3` KiB)** combined (`59.3%` smaller than the `2,429,927` B packed-interval arrays; **`69.5×` smaller** in retained Python memory than the object trie, vs `27.8×` for packed intervals).

NVIDIA GeForce RTX 5060 Ti, CuPy 13.4.1, CUDA runtime 12.8. One upload of 2,429,927 index bytes took 1.502 ms; host keeps `600,344` B arithmetic-compressed dictionary (no uncompressed word list).

| Phrase | Lengths | Answers | Decoded | Trie (ms) | Packed (ms) | Arithmetic (ms) | Products (ms) | CUDA+AC (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `listen` | 6 | 5 | 5 | 0.340 | 0.500 | 1.564 | 4.693 | 0.592 |
| `listen` | Any | 12 | 17 | 0.715 | 1.844 | 2.436 | 4.527 | 0.781 |
| `astronomer` | 4, 6 | 116 | 137 | 15.760 | 39.361 | 7.251 | 7.212 | 2.570 |
| `astronomer` | Any | 2,203 | 407 | 87.482 | 172.807 | 30.563 | 117.487 | 10.337 |
| `dormitory` | Any | 75 | 56 | 7.015 | 15.118 | 2.544 | 9.551 | 1.437 |
| `qzxjqz` | Any | 0 | 0 | 0.060 | 0.072 | 0.081 | 4.268 | 0.413 |

All 109,170 lexical ranks and arithmetic-decoded spellings round-tripped identically. Across 6 queries, packed-interval CPU, arithmetic-coded CPU and CUDA+AC searches matched the object trie in exact answer order and whole-word search agreed on the complete answer sets.
