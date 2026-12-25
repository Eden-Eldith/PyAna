from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import threading
import time
from types import ModuleType

import pytest

import benchmark_pyana as bench
from benchmark_pyana import TrieBaseline
from benchmarks.native import boundary_bits, export_k10


ROOT = Path(__file__).resolve().parent


def _load(name: str, filename: str) -> ModuleType:
    path = ROOT / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


engine = _load("test_pyana_engine", "PyAna-Engine_V_1.0.3.py")
wordlists = _load("test_pyana_wordlists", "PyAna-Wordlists_V_1.0.3.py")
gui = _load("test_pyana_gui", "PyAna-GUI_V_1.0.3.py")


@pytest.fixture(
    params=[engine.WordTree, engine.PackedIntervalTree, TrieBaseline],
    ids=["arithmetic-coded", "packed-intervals", "trie-baseline"],
)
def tree_type(request: pytest.FixtureRequest):
    return request.param


def test_single_and_multiword_anagrams(tree_type) -> None:
    words = ["listen", "silent", "enlist", "tinsel", "astronomer", "moon", "starer"]
    tree = tree_type(words)

    single = tree.find_anagrams("listen")
    assert set(single.anagrams) == {"enlist", "listen", "silent", "tinsel"}
    assert not single.timed_out

    multi = tree.find_anagrams("astronomer", min_word_length=4)
    assert "moon starer" in multi.anagrams
    assert "astronomer" in multi.anagrams


def test_proper_nouns_capitalised(tree_type) -> None:
    words = ["London", "cat", "Cat", "Tom", "Marvolo", "Riddle", "lord", "voldemort", "I", "am"]
    tree = tree_type(words)

    # Lowercase form 'cat' should win over capitalized 'Cat', while 'London' stays capitalized.
    res = tree.find_anagrams("donlon act")
    assert "London cat" in res.anagrams or "cat London" in res.anagrams
    assert all("Cat" not in line for line in res.anagrams)

    voldemort = tree.find_anagrams("I am Lord Voldemort", word_lengths="3, 7, 6")
    assert voldemort.anagrams == ["Tom Marvolo Riddle"]


def test_word_lengths_and_validation(tree_type) -> None:
    words = ["cat", "dog", "act", "god", "door", "or"]
    tree = tree_type(words)

    res = tree.find_anagrams("cat dog", word_lengths="3, 3")
    assert "act dog" in res.anagrams
    assert "cat dog" in res.anagrams

    with pytest.raises(ValueError, match="does not match input letter count"):
        tree.find_anagrams("cat dog", word_lengths="2, 2")


def test_pattern_known_letters(tree_type) -> None:
    words = ["cat", "dog", "act", "god", "dot", "cog"]
    tree = tree_type(words)

    # Space-separated pattern infers word lengths [3, 3]
    res = tree.find_anagrams("tac god", pattern="c_t d__")
    assert res.anagrams == ["cat dog"]

    # Spaceless pattern combined with explicit word_lengths
    res2 = tree.find_anagrams("tac god", word_lengths="3 3", pattern="_o_c__")
    assert res2.anagrams == ["dog cat", "god cat"]


def test_wildcards_and_required_letters(tree_type) -> None:
    words = ["listen", "silent", "enlist", "tinsel", "inlet", "tines"]
    tree = tree_type(words)

    res = tree.find_anagrams("lis?en", required_letters="t")
    assert set(res.anagrams) == {"enlist", "listen", "silent", "tinsel"}

    impossible = tree.find_anagrams("listen", required_letters="z")
    assert impossible.anagrams == []


def test_unique_word_sets_deduplication(tree_type) -> None:
    words = ["cat", "dog"]
    tree = tree_type(words)

    unique_unconstrained = tree.find_anagrams("cat dog", unique_word_sets=True)
    assert unique_unconstrained.anagrams == ["cat dog"]

    all_perms = tree.find_anagrams("cat dog", unique_word_sets=False)
    assert set(all_perms.anagrams) == {"cat dog", "dog cat"}

    unique_lengths = tree.find_anagrams("cat dog", word_lengths="3, 3", unique_word_sets=True)
    assert unique_lengths.anagrams == ["cat dog"]


def test_time_limit_exceeded_message_and_cancel(tree_type) -> None:
    # Build a dense word list of short words to guarantee many combinations
    letters = "abcdefghij"
    words = [a + b for a in letters for b in letters]
    tree = tree_type(words)

    # Force immediate timeout with a tiny deadline
    res = tree.find_anagrams("aabbccddeeffgghhiijj", time_limit=0.0001)
    assert res.timed_out is True
    lines = res.format_lines()
    assert lines[-1] == "**time limit exceeded**"

    # Test cancel_event stops immediately
    cancel_evt = threading.Event()
    cancel_evt.set()
    res_cancel = tree.find_anagrams("aabbccddeeffgghhiijj", time_limit=10.0, cancel_event=cancel_evt)
    assert res_cancel.cancelled and res_cancel.nodes_visited == 0
    assert not res_cancel.anagrams


def test_callback_limits_on_short_search(tree_type) -> None:
    tree = tree_type(["balloon", "nollabo"])
    seen = []
    res = tree.find_anagrams("balloon", max_results=1, on_result=seen.append)
    assert res.truncated and res.anagrams == seen == ["balloon"]
    stop = threading.Event()
    res = tree.find_anagrams("balloon", cancel_event=stop, on_result=lambda _: stop.set())
    assert res.cancelled and res.anagrams == ["balloon"]


def test_checking_letters_allow_unmarked_word_breaks(tree_type) -> None:
    tree = tree_type(["cat", "dog", "dogcat", "act", "god"])
    # Blanks at either end count, and a valid word order can be non-lexical.
    answer = tree.find_anagrams("catdo?", checking_letters=" ogc1 ", required_letters="g")
    assert answer.anagrams == ["dog cat", "dogcat"]
    assert tree.find_anagrams(
        "catdog", checking_letters=" ogc1 ", word_lengths=(3, 3)
    ).anagrams == ["dog cat"]
    assert (tree.find_anagrams("catdog", checking_letters="......").anagrams
            == tree.find_anagrams("catdog").anagrams)
    with pytest.raises(ValueError, match="slots"):
        tree.find_anagrams("catdog", checking_letters="cat")
    with pytest.raises(ValueError, match="either"):
        tree.find_anagrams("catdog", pattern="cat dog", checking_letters="......")


def test_min_length_also_applies_to_fixed_slots(tree_type) -> None:
    tree = tree_type(["a", "cat"])
    assert not tree.find_anagrams("acat", word_lengths=(1, 3), min_word_length=2).anagrams
    assert not tree.find_anagrams("a", max_words=1, min_word_length=2).anagrams


def test_packed_prefix_and_terminal_boundaries() -> None:
    tree = engine.PackedIntervalTree(["charge", "charger", "chart", "check", "Été"])
    first = next(tree.root.candidates("c", {}, 1, 0))[1]
    assert (first.prefix, first.low, first.high) == ("ch", 0, 4)
    shared = next(first.candidates("a", {}, 1, 0))[1]
    assert (shared.prefix, shared.low, shared.high) == ("char", 0, 3)
    terminal = next(shared.candidates("g", {}, 1, 0))[1]
    assert (terminal.prefix, terminal.word_id, terminal.high) == ("charge", 0, 2)
    for cls in (engine.WordTree, engine.PackedIntervalTree):
        solver = cls(["charge", "charger", "chart", "check", "Été"])
        assert solver.find_anagrams("érétcharg", word_lengths=(3, 6)).anagrams == []
        assert solver.find_anagrams("ÉTÉcharge", word_lengths=(3, 6)).anagrams == ["Été charge"]
        assert solver.find_anagrams("charger").anagrams == ["charger"]


@pytest.mark.parametrize("phrase, options", [
    ("b?ll?on", {"required_letters": "oo", "pattern": "b_l___n"}),
    ("b?ll?on", {"pattern": "b__l_on"}),
    ("ballo??", {"checking_letters": ".a....n"}),
    ("catballoon", {"max_words": 2, "unique_word_sets": False}),
    ("catballoon", {"word_lengths": (7, 3), "pattern": "b.....n..."}),
    ("balloonballoon", {"min_word_length": 3}),
    ("ballo??", {"max_results": 2}),
    ("Café", {"pattern": "ca_e"}),
])
def test_compressed_and_packed_match_single_letter_steps(phrase, options) -> None:
    words = ["ball", "balloon", "ballet", "balloons", "ablooln", "on", "oon",
             "cat", "act", "balcony", "baloney", "Café", "face"]
    ac_tree = engine.WordTree(words, fold_accents=True)
    packed = engine.PackedIntervalTree(words, fold_accents=True)
    trie = TrieBaseline(words, fold_accents=True)
    res_ac = ac_tree.find_anagrams(phrase, **options)
    res_packed = packed.find_anagrams(phrase, **options)
    res_trie = trie.find_anagrams(phrase, **options)
    assert res_ac.anagrams == res_trie.anagrams and res_ac.anagrams
    assert res_packed.anagrams == res_trie.anagrams
    assert res_ac.truncated == res_packed.truncated == res_trie.truncated
    assert res_packed.nodes_visited <= res_trie.nodes_visited


def test_packed_intervals_and_terminal_rank() -> None:
    tree = engine.PackedIntervalTree(["a", "an", "ant", "ape", "bet"])
    root = tree.root
    assert (root.low, root.high) == (0, 5)
    branches = list(root.candidates(None, {}, 1, 0))
    assert [(letter, node.low, node.high) for letter, node in branches] == [
        ("a", 0, 4), ("b", 4, 5),
    ]
    a_node = branches[0][1]
    assert branches[1][1].tail == "et"
    assert a_node.word_id == 0
    child = next(a_node.candidates("n", {}, 1, 0))[1]
    assert (child.low, child.high, child.word_id) == (1, 3, 1)
    assert [letter for letter, _ in a_node.candidates(None, {}, 1, 3)] == ["p"]
    assert tree.find_anagrams("anan", word_lengths=(2, 2)).anagrams == ["an an"]
    assert engine.WordTree(["a", "an", "ant", "ape", "bet"]).find_anagrams(
        "anan", word_lengths=(2, 2)
    ).anagrams == ["an an"]


def test_arithmetic_long_words_and_non_ascii_letters() -> None:
    long_word = "é" * 40
    very_long_word = "ñ" * 120  # Forces >255 encoded bits to exercise long_lengths overflow
    for backend in ("arithmetic", "packed_intervals"):
        result = engine.solve_anagrams(
            long_word, ["é", long_word, very_long_word], pattern="é" + "_" * 39, backend=backend
        )
        assert result.anagrams == [long_word]
    ac_dict = engine.ArithmeticDictionary(["é", long_word, very_long_word])
    assert [ac_dict.decode(i) for i in range(3)] == ["é", long_word, very_long_word]
    folded = engine.ArithmeticWordTree(["Café"], fold_accents=True)
    assert folded.find_anagrams("face").anagrams == ["Café"]


def test_literal_arithmetic_codec_and_selective_decompression() -> None:
    words = bench.frozen_sample()
    plain_bytes = len("\n".join(words).encode("ascii"))
    tree = engine.WordTree(words)
    # Dictionary must genuinely entropy-compress below raw plain text and PyAna 1.0.2's 310,075 B.
    assert tree.compressed_dictionary_bytes < plain_bytes
    assert tree.storage_bytes < 200_000 < 310_075
    # Exact 1-based rank IDs from native C++ search (10718 -> 'moon', 15297 -> 'starer').
    assert tree.decode_word(10718 - 1) == "moon"
    assert tree.decode_word(15297 - 1) == "starer"

    tree.dictionary.decode_calls = 0
    miss = tree.find_anagrams("qzxjqz", time_limit=None)
    assert miss.anagrams == []
    assert miss.words_decoded == 0 and tree.dictionary.decode_calls == 0

    hit = tree.find_anagrams("astronomer", word_lengths=(4, 6), time_limit=None)
    assert "moon starer" in hit.anagrams
    assert len(hit.anagrams) == 15
    assert 0 < hit.words_decoded <= 30


def test_nathan_long_109k_fits_inside_one_mib() -> None:
    if not (ROOT / "Wordlists" / "longest_to_shortest.txt").exists():
        pytest.skip("Optional Nathan Long dictionary required. See README.md.")
    words = wordlists.load_wordlist(ROOT / "Wordlists" / "longest_to_shortest.txt")
    tree = engine.WordTree(words)
    assert tree.word_count == 109_170
    # Combined arithmetic-compressed dictionary + numeric search keys must fit under 1 MiB (1,048,576 B).
    assert tree.storage_bytes < 1_048_576
    miss = tree.find_anagrams("qzxjqz", time_limit=None)
    assert miss.anagrams == [] and miss.words_decoded == 0
    constrained = tree.find_anagrams("astronomer", word_lengths=(4, 6), time_limit=None)
    assert len(constrained.anagrams) == 116
    assert "moon starer" in constrained.anagrams
    assert constrained.words_decoded < 200


def test_frozen_workload_and_k10_export(tmp_path: Path) -> None:
    words = bench.frozen_sample()
    assert len(words) == 18_000 and bench.SAMPLE_WORDS.issubset(words)
    ac_tree = engine.WordTree(words)
    packed = engine.PackedIntervalTree(words)
    trie = TrieBaseline(words)
    bench.verify_ranks(packed, words)
    bench.verify_arithmetic_dictionary(ac_tree, words)
    assert packed.index_array_bytes == 310_075
    for (phrase, lengths), expected in zip(bench.QUERIES, [5, 5, 15, 98, 1, 0], strict=True):
        ac_answer = ac_tree.find_anagrams(phrase, word_lengths=lengths, time_limit=None)
        packed_answer = packed.find_anagrams(phrase, word_lengths=lengths, time_limit=None)
        reference = trie.find_anagrams(phrase, word_lengths=lengths, time_limit=None)
        assert len(ac_answer.anagrams) == expected
        assert ac_answer.anagrams == reference.anagrams
        assert packed_answer.anagrams == reference.anagrams
        assert packed_answer.nodes_visited <= reference.nodes_visited
        if expected == 0:
            assert ac_answer.words_decoded == 0
    path = export_k10(
        packed, words, bench.QUERIES, trie, tmp_path / "sample.h", ac_dict=ac_tree.dictionary
    )
    header = path.read_text(encoding="utf-8")
    assert "constexpr unsigned capacity = 98;" in header
    assert '{"astronomer", 10, 520, 10, 15}' in header
    assert "static const ArithmeticDict compressed_dict" in header
    assert '"moon starer",' in header
    assert boundary_bits("astronomer", (4, 6)) == (1 << 3) | (1 << 9)
    with pytest.raises(ValueError, match="distinct lengths"):
        boundary_bits("listen", (3, 3))


def test_benchmark_only_writes_with_append(tmp_path: Path, monkeypatch, capsys) -> None:
    log = tmp_path / "PyAna_Arithmetic_Coding_Results.md"
    monkeypatch.setattr(bench, "ROOT", tmp_path)
    monkeypatch.setattr(bench, "REPORT", log)
    monkeypatch.setattr(bench, "installed_cmudict", lambda: None)
    # Exercise the real CLI and report writer without timing the solvers.
    monkeypatch.setattr(bench, "compare", lambda name, words, **kw: [f"### {name}"])
    monkeypatch.setattr(sys, "argv", ["benchmark_pyana.py"])

    bench.main()
    assert not log.exists()
    assert "### Bundled starter" in capsys.readouterr().out

    history = b"# Previous runs\r\n\r\n## Deterministic path probe\r\n"
    log.write_bytes(history)
    bench.main()
    assert log.read_bytes() == history
    assert "### CMUdict sample" in capsys.readouterr().out

    monkeypatch.setattr(sys, "argv", ["benchmark_pyana.py", "--append"])
    bench.main()
    updated = log.read_bytes()
    assert updated.startswith(history)
    assert updated[len(history):].count(b"## PyAna ") == 1


def test_readme_example_preserves_starter_spelling() -> None:
    words = wordlists.load_wordlist(ROOT / "Wordlists" / "english_starter.txt")
    result = engine.WordTree(words).find_anagrams("I am Lord Voldemort", word_lengths="3, 7, 6")
    assert result.format_text() == "tom marvolo riddle"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"# {result.format_text()}" in readme.splitlines()


def test_linux_allocation_distinguishes_visible_and_limited_ram(monkeypatch) -> None:
    info = {
        "/proc/meminfo": "MemTotal: 8388608 kB",
        "/sys/fs/cgroup/memory.max": str(4 * 2**30),
        "/sys/fs/cgroup/cpu.max": "400000 100000",
    }
    monkeypatch.setattr(bench.sys, "platform", "linux")
    monkeypatch.setattr(bench, "linux_value", lambda p: info.get(Path(p).as_posix(), ""))
    report = bench.allocation()
    assert "8,192.0 MiB kernel-visible" in report
    assert "4,096.0 MiB cgroup memory limit" in report
    assert "4 CPUs by cgroup quota" in report


def test_wordlists_discovery_and_loading(tmp_path: Path) -> None:
    sample_file = tmp_path / "custom.txt"
    sample_file.write_text(
        "# comment line\n\nParis\ncafé\nApple\napple\n12345\nhello!\n",
        encoding="utf-8",
    )

    found = wordlists.discover_wordlists(tmp_path)
    assert [w.name for w in found] == ["custom"]

    loaded = wordlists.load_wordlist(sample_file, fold_accents=True)
    assert "Paris" in loaded
    assert "apple" in loaded
    assert "Apple" not in loaded
    assert "café" in loaded
    assert "12345" not in loaded
    assert "hello!" not in loaded

    # Verify starter wordlist in repository loads cleanly
    repo_lists = wordlists.discover_wordlists()
    assert any(item.name == "english_starter" for item in repo_lists)
    name, starter_words = wordlists.load_default_wordlist()
    assert name == "english_starter"
    assert "phoneboxes" in starter_words


def test_gui_search_and_checking_letters(tmp_path: Path) -> None:
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display unavailable in this environment")
        return

    root.withdraw()
    app = gui.PyAnaApp(root)
    assert app.word_tree is not None
    assert app.word_tree.word_count > 100

    def solve(phrase):
        app.phrase_var.set(phrase)
        app.start_search()
        deadline = time.monotonic() + 5.0
        while app._poll_job is not None and time.monotonic() < deadline:
            root.update()
            time.sleep(0.02)
        root.update()
        assert app._poll_job is None
        return app.results_text.get("1.0", tk.END).strip()

    try:
        assert engine.__version__ in root.title()
        assert "arithmetic-compressed" in app.dict_status_var.get()
        assert "silent" in solve("listen")
        custom = tmp_path / "french.txt"
        custom.write_text("Café\nchat\n", encoding="utf-8-sig")
        app.wordlist_entries["french"] = custom
        app.dictionary_var.set("french")
        app.fold_accents_var.set(True)
        app._load_selected_wordlist()
        app.pattern_mode.set("Checking letters")
        app.pattern_var.set(" h.t1a. ")
        assert solve("face chat") == "chat Café"
    finally:
        app._on_close()
