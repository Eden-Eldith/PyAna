"""Discover and import dictionaries relative to this PyAna installation."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import unicodedata

WORDLISTS_DIR = Path(__file__).resolve().parent / "Wordlists"
SUPPORTED_EXTENSIONS = {".txt", ".dict", ".dic", ".lst", ".words"}

BUILTIN_FALLBACK_WORDS: tuple[str, ...] = (
    "a",
    "an",
    "and",
    "Andy",
    "astronomer",
    "cat",
    "dog",
    "enlist",
    "I",
    "in",
    "listen",
    "London",
    "lord",
    "marvolo",
    "moon",
    "phoneboxes",
    "riddle",
    "silent",
    "starer",
    "the",
    "tinsel",
    "tom",
    "voldemort",
)


@dataclass(frozen=True)
class WordlistInfo:
    name: str
    path: Path
    size_bytes: int


def get_wordlists_dir() -> Path:
    WORDLISTS_DIR.mkdir(parents=True, exist_ok=True)
    return WORDLISTS_DIR


def normalize_word(word: str, *, fold_accents: bool = False) -> str:
    text = word.strip()
    if fold_accents:
        decomposed = unicodedata.normalize("NFKD", text)
        text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return text.casefold()


def _is_valid_alpha_word(word: str, *, fold_accents: bool = False) -> bool:
    if not word:
        return False
    normalized = normalize_word(word, fold_accents=fold_accents)
    return bool(normalized) and normalized.isalpha()


def discover_wordlists(directory: Path | str | None = None) -> list[WordlistInfo]:
    target_dir = Path(directory) if directory is not None else get_wordlists_dir()
    if not target_dir.is_dir():
        return []

    found: list[WordlistInfo] = []
    for entry in sorted(target_dir.iterdir(), key=lambda p: p.name.casefold()):
        if entry.is_file() and entry.suffix.casefold() in SUPPORTED_EXTENSIONS:
            found.append(
                WordlistInfo(
                    name=entry.stem,
                    path=entry,
                    size_bytes=entry.stat().st_size,
                )
            )
    return found


def load_wordlist(
    source: Path | str,
    *,
    min_length: int = 1,
    fold_accents: bool = False,
    preserve_case: bool = True,
    encoding: str = "utf-8-sig",
) -> list[str]:
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Wordlist file not found: {path}")

    # Store preferred display string per normalized word key.
    # If both lowercase and capitalized forms appear, prefer lowercase.
    entries: dict[str, str] = {}
    is_dic = path.suffix.casefold() == ".dic"

    with path.open("r", encoding=encoding, errors="replace") as handle:
        for line_index, raw_line in enumerate(handle):
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue

            # Hunspell .dic files start with a word count on line 1 and may use /flags.
            if is_dic and line_index == 0 and line.isdigit():
                continue

            token = line.split()[0]
            if is_dic and "/" in token:
                token = token.split("/", 1)[0]

            if not _is_valid_alpha_word(token, fold_accents=fold_accents):
                continue

            norm = normalize_word(token, fold_accents=fold_accents)
            if len(norm) < min_length:
                continue

            display = token if preserve_case else norm
            existing = entries.get(norm)
            if existing is None:
                entries[norm] = display
            elif preserve_case and existing != norm and display == norm:
                entries[norm] = display

    return list(entries.values())


def load_default_wordlist(
    directory: Path | str | None = None,
    *,
    min_length: int = 1,
    fold_accents: bool = False,
    preserve_case: bool = True,
) -> tuple[str, list[str]]:
    available = discover_wordlists(directory)
    if available:
        chosen = available[0]
        return chosen.name, load_wordlist(
            chosen.path,
            min_length=min_length,
            fold_accents=fold_accents,
            preserve_case=preserve_case,
        )
    fallback = [w for w in BUILTIN_FALLBACK_WORDS if len(w) >= min_length]
    return "built-in starter", fallback


def copy_wordlist_to_directory(
    source: Path | str,
    directory: Path | str | None = None,
) -> Path:
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(f"Wordlist file not found: {src}")
    target_dir = Path(directory) if directory is not None else get_wordlists_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / src.name
    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
    return dest
