# Tkinter Gui
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import importlib.util
from pathlib import Path
import queue
import sys
import threading
from types import ModuleType


def _load_sibling_module(module_name: str, filename: str) -> ModuleType:
    module_path = Path(__file__).resolve().parent / filename
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {filename} from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


engine_mod = _load_sibling_module("pyana_engine", "PyAna-Engine_V_1.0.3.py")
wordlists_mod = _load_sibling_module("pyana_wordlists", "PyAna-Wordlists_V_1.0.3.py")


class PyAnaApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"PyAna {engine_mod.__version__} — Crossword Anagramiser")
        self.root.geometry("760x620")
        self.root.minsize(640, 500)

        self.word_tree = None
        self.wordlist_entries: dict[str, Path] = {}
        self.cancel_event: threading.Event | None = None
        self.search_thread: threading.Thread | None = None
        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._poll_job: str | None = None

        self.dictionary_var = tk.StringVar()
        self.fold_accents_var = tk.BooleanVar(value=False)
        self.phrase_var = tk.StringVar()
        self.word_lengths_var = tk.StringVar()
        self.pattern_var = tk.StringVar()
        self.pattern_mode = tk.StringVar(value="Word pattern")
        self.required_letters_var = tk.StringVar()

        self.unique_sets_var = tk.BooleanVar(value=True)
        self.min_word_len_var = tk.IntVar(value=1)
        self.max_words_var = tk.IntVar(value=0)
        self.time_limit_var = tk.DoubleVar(value=engine_mod.DEFAULT_TIME_LIMIT_SECONDS)
        self.max_results_var = tk.IntVar(value=2000)

        self.dict_status_var = tk.StringVar(value="Loading wordlist...")
        self.status_var = tk.StringVar(value="Ready.")

        self._build_ui()
        self._refresh_wordlists(load_selected=True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(3, weight=1)

        # Dictionary selection frame
        dict_frame = ttk.LabelFrame(main, text="Dictionary", padding=8)
        dict_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        dict_frame.columnconfigure(1, weight=1)

        ttk.Label(dict_frame, text="Wordlist:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.dict_combo = ttk.Combobox(
            dict_frame,
            textvariable=self.dictionary_var,
            state="readonly",
        )
        self.dict_combo.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.dict_combo.bind("<<ComboboxSelected>>", lambda _e: self._load_selected_wordlist())

        ttk.Button(dict_frame, text="Import File...", command=self._import_wordlist).grid(
            row=0, column=2, padx=(0, 4)
        )
        ttk.Button(dict_frame, text="Reload", command=lambda: self._refresh_wordlists(True)).grid(
            row=0, column=3, padx=(0, 8)
        )
        ttk.Checkbutton(
            dict_frame, text="Fold accents", variable=self.fold_accents_var,
            command=self._load_selected_wordlist,
        ).grid(row=0, column=4)

        ttk.Label(dict_frame, textvariable=self.dict_status_var).grid(
            row=1, column=0, columnspan=5, sticky="w", pady=(4, 0)
        )

        # Search parameters frame
        input_frame = ttk.LabelFrame(main, text="Anagram Query", padding=8)
        input_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        input_frame.columnconfigure(1, weight=1)

        ttk.Label(input_frame, text="Phrase / Letters:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self.phrase_entry = ttk.Entry(input_frame, textvariable=self.phrase_var)
        self.phrase_entry.grid(row=0, column=1, sticky="ew", pady=3)
        self.phrase_entry.bind("<Return>", lambda _e: self.start_search())
        ttk.Label(input_frame, text="(use ? or * for wildcards)").grid(
            row=0, column=2, sticky="w", padx=(8, 0)
        )

        ttk.Label(input_frame, text="Word Lengths:").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=3
        )
        lengths_entry = ttk.Entry(input_frame, textvariable=self.word_lengths_var)
        lengths_entry.grid(row=1, column=1, sticky="ew", pady=3)
        lengths_entry.bind("<Return>", lambda _e: self.start_search())
        ttk.Label(input_frame, text="(e.g. 4, 5 or leave blank)").grid(
            row=1, column=2, sticky="w", padx=(8, 0)
        )

        mode = ttk.Combobox(
            input_frame, textvariable=self.pattern_mode, state="readonly", width=16,
            values=("Word pattern", "Checking letters"),
        )
        mode.grid(row=2, column=0, sticky="w", padx=(0, 8), pady=3)
        pattern_entry = ttk.Entry(input_frame, textvariable=self.pattern_var)
        pattern_entry.grid(row=2, column=1, sticky="ew", pady=3)
        pattern_entry.bind("<Return>", lambda _e: self.start_search())
        hint = ttk.Label(input_frame, text="(e.g. _a__ _o___ or ?a??)")
        hint.grid(row=2, column=2, sticky="w", padx=(8, 0))
        mode.bind("<<ComboboxSelected>>", lambda _e: hint.configure(
            text="(spaces and digits count as blanks)"
            if self.pattern_mode.get() == "Checking letters" else "(e.g. _a__ _o___ or ?a??)"
        ))

        ttk.Label(input_frame, text="Required Letters:").grid(
            row=3, column=0, sticky="w", padx=(0, 8), pady=3
        )
        req_entry = ttk.Entry(input_frame, textvariable=self.required_letters_var)
        req_entry.grid(row=3, column=1, sticky="ew", pady=3)
        req_entry.bind("<Return>", lambda _e: self.start_search())
        ttk.Label(input_frame, text="(letters known to be in solution)").grid(
            row=3, column=2, sticky="w", padx=(8, 0)
        )

        # Options & action buttons frame
        action_bar = ttk.Frame(main)
        action_bar.grid(row=2, column=0, sticky="ew", pady=(0, 8))

        opts_inner = ttk.Frame(action_bar)
        opts_inner.pack(fill=tk.X, pady=(0, 6))

        ttk.Checkbutton(
            opts_inner,
            text="Unique word sets",
            variable=self.unique_sets_var,
        ).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(opts_inner, text="Min len:").pack(side=tk.LEFT)
        ttk.Spinbox(
            opts_inner, from_=1, to=20, width=4, textvariable=self.min_word_len_var
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(opts_inner, text="Max words (0=any):").pack(side=tk.LEFT)
        ttk.Spinbox(
            opts_inner, from_=0, to=20, width=4, textvariable=self.max_words_var
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(opts_inner, text="Time limit (s):").pack(side=tk.LEFT)
        ttk.Spinbox(
            opts_inner,
            from_=0.0,
            to=300.0,
            increment=1.0,
            width=5,
            textvariable=self.time_limit_var,
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(opts_inner, text="Max results (0=all):").pack(side=tk.LEFT)
        ttk.Spinbox(
            opts_inner,
            from_=0,
            to=100000,
            increment=500,
            width=6,
            textvariable=self.max_results_var,
        ).pack(side=tk.LEFT, padx=(4, 0))

        buttons_inner = ttk.Frame(action_bar)
        buttons_inner.pack(fill=tk.X)

        self.solve_btn = ttk.Button(buttons_inner, text="Solve", command=self.start_search)
        self.solve_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.stop_btn = ttk.Button(
            buttons_inner, text="Stop", command=self.stop_search, state=tk.DISABLED
        )
        self.stop_btn.pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(buttons_inner, text="Clear", command=self._clear_all).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(buttons_inner, text="Copy Results", command=self._copy_results).pack(
            side=tk.LEFT
        )

        # Results display
        results_frame = ttk.LabelFrame(main, text="Results", padding=6)
        results_frame.grid(row=3, column=0, sticky="nsew")
        results_frame.columnconfigure(0, weight=1)
        results_frame.rowconfigure(0, weight=1)

        self.results_text = tk.Text(
            results_frame,
            wrap=tk.NONE,
            font=("Consolas", 10),
            state=tk.DISABLED,
        )
        y_scroll = ttk.Scrollbar(
            results_frame, orient=tk.VERTICAL, command=self.results_text.yview
        )
        x_scroll = ttk.Scrollbar(
            results_frame, orient=tk.HORIZONTAL, command=self.results_text.xview
        )
        self.results_text.configure(
            yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set
        )
        self.results_text.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")

        # Status bar
        status_bar = ttk.Label(
            main, textvariable=self.status_var, relief=tk.SUNKEN, anchor="w", padding=(6, 2)
        )
        status_bar.grid(row=4, column=0, sticky="ew", pady=(8, 0))

        self.phrase_entry.focus_set()

    def _refresh_wordlists(self, load_selected: bool = False) -> None:
        discovered = wordlists_mod.discover_wordlists()
        self.wordlist_entries = {info.name: info.path for info in discovered}

        names = list(self.wordlist_entries.keys())
        if not names:
            names = ["built-in starter"]

        self.dict_combo["values"] = names
        if self.dictionary_var.get() not in names:
            self.dictionary_var.set(names[0])

        if load_selected:
            self._load_selected_wordlist()

    def _load_selected_wordlist(self) -> None:
        name = self.dictionary_var.get()

        try:
            path = self.wordlist_entries.get(name)
            fold = self.fold_accents_var.get()
            if path is not None:
                words = wordlists_mod.load_wordlist(path, fold_accents=fold)
                source_label = path.name
            else:
                name, words = wordlists_mod.load_default_wordlist(fold_accents=fold)
                source_label = name

            self.word_tree = engine_mod.WordTree(words, fold_accents=fold)
            self.dict_status_var.set(
                f"Loaded {self.word_tree.word_count:,} unique words from {source_label} "
                f"({self.word_tree.storage_bytes / 1024:,.1f} KiB arithmetic-compressed)."
            )
            self.status_var.set("Ready.")
        except Exception as exc:
            self.word_tree = None
            messagebox.showerror("Wordlist Error", f"Failed to load wordlist:\n{exc}")
            self.dict_status_var.set("Error loading wordlist.")

    def _import_wordlist(self) -> None:
        selected = filedialog.askopenfilename(
            title="Select Wordlist File",
            filetypes=[
                ("Wordlists", "*.txt *.dict *.dic *.lst *.words"),
                ("All files", "*.*"),
            ],
        )
        if not selected:
            return
        try:
            dest = wordlists_mod.copy_wordlist_to_directory(selected)
            self._refresh_wordlists(load_selected=False)
            self.dictionary_var.set(dest.stem)
            self._load_selected_wordlist()
        except Exception as exc:
            messagebox.showerror("Import Error", f"Could not import wordlist:\n{exc}")

    def _set_results_text(self, text: str) -> None:
        self.results_text.configure(state=tk.NORMAL)
        self.results_text.delete("1.0", tk.END)
        if text:
            self.results_text.insert("1.0", text)
        self.results_text.configure(state=tk.DISABLED)

    def _clear_all(self) -> None:
        self.phrase_var.set("")
        self.word_lengths_var.set("")
        self.pattern_var.set("")
        self.required_letters_var.set("")
        self._set_results_text("")
        self.status_var.set("Cleared.")
        self.phrase_entry.focus_set()

    def _copy_results(self) -> None:
        text = self.results_text.get("1.0", tk.END).strip()
        if not text:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set("Results copied to clipboard.")

    def start_search(self) -> None:
        if self.search_thread is not None and self.search_thread.is_alive():
            return
        if self.word_tree is None:
            messagebox.showwarning("No Dictionary", "Please load a wordlist first.")
            return

        phrase = self.phrase_var.get().strip()
        if not phrase:
            messagebox.showinfo("Empty Input", "Please enter a phrase or letters to anagramise.")
            self.phrase_entry.focus_set()
            return

        word_lengths = self.word_lengths_var.get().strip() or None
        checking = self.pattern_mode.get() == "Checking letters"
        mask = self.pattern_var.get() or None
        required_letters = self.required_letters_var.get().strip() or None

        try:
            min_word_len = int(self.min_word_len_var.get())
            max_words_val = int(self.max_words_var.get())
            time_limit_val = float(self.time_limit_var.get())
            max_results_val = int(self.max_results_var.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("Invalid Option", "Please check your numeric search options.")
            return

        max_words = max_words_val if max_words_val > 0 else None
        max_results = max_results_val if max_results_val > 0 else None
        time_limit = time_limit_val if time_limit_val > 0 else None
        unique_word_sets = bool(self.unique_sets_var.get())

        self.cancel_event = threading.Event()
        self.result_queue = queue.Queue()
        self.solve_btn.configure(state=tk.DISABLED)
        self.stop_btn.configure(state=tk.NORMAL)
        self._set_results_text("")
        self.status_var.set("Searching...")

        tree = self.word_tree
        cancel_event = self.cancel_event
        out_queue = self.result_queue

        def worker() -> None:
            try:
                result = tree.find_anagrams(
                    phrase,
                    word_lengths=word_lengths,
                    pattern=None if checking else mask,
                    checking_letters=mask if checking else None,
                    required_letters=required_letters,
                    min_word_length=min_word_len,
                    max_words=max_words,
                    unique_word_sets=unique_word_sets,
                    time_limit=time_limit,
                    max_results=max_results,
                    cancel_event=cancel_event,
                )
                out_queue.put(("ok", result))
            except Exception as exc:
                out_queue.put(("err", exc))

        self.search_thread = threading.Thread(target=worker, daemon=True)
        self.search_thread.start()
        self._poll_results()

    def _poll_results(self) -> None:
        try:
            kind, payload = self.result_queue.get_nowait()
        except queue.Empty:
            if self.search_thread is not None and self.search_thread.is_alive():
                self._poll_job = self.root.after(25, self._poll_results)
                return
            try:
                kind, payload = self.result_queue.get_nowait()
            except queue.Empty:
                self._poll_job = None
                return

        self._poll_job = None
        if kind == "ok":
            self._on_search_complete(payload)
        else:
            self._on_search_error(payload)  # type: ignore[arg-type]

    def stop_search(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
            self.status_var.set("Stopping search...")

    def _on_search_complete(self, result: object) -> None:
        self.solve_btn.configure(state=tk.NORMAL)
        self.stop_btn.configure(state=tk.DISABLED)

        output_text = result.format_text()  # type: ignore[attr-defined]
        self._set_results_text(output_text)

        count = len(result.anagrams)  # type: ignore[attr-defined]
        elapsed = result.elapsed_seconds  # type: ignore[attr-defined]
        decoded = getattr(result, "words_decoded", 0)
        flags: list[str] = []
        if result.timed_out:  # type: ignore[attr-defined]
            flags.append(engine_mod.TIME_LIMIT_EXCEEDED_MESSAGE)
        if result.cancelled:  # type: ignore[attr-defined]
            flags.append("cancelled")
        if result.truncated:  # type: ignore[attr-defined]
            flags.append("result limit reached")

        suffix = f" ({', '.join(flags)})" if flags else ""
        self.status_var.set(
            f"Found {count:,} anagram(s) in {elapsed:.3f}s "
            f"[{decoded:,} word(s) arithmetic-decoded]{suffix}."
        )

    def _on_search_error(self, error: Exception) -> None:
        self.solve_btn.configure(state=tk.NORMAL)
        self.stop_btn.configure(state=tk.DISABLED)
        self.status_var.set(f"Error: {error}")
        messagebox.showerror("Search Error", str(error))

    def _on_close(self) -> None:
        if self._poll_job is not None:
            self.root.after_cancel(self._poll_job)
            self._poll_job = None
        if self.cancel_event is not None:
            self.cancel_event.set()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    PyAnaApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
