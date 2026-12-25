# PyAna Engine
from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from math import gcd
import re
import threading
import time
from typing import Callable, Iterable, Iterator, Literal, Protocol, Sequence
import unicodedata

__version__ = "1.0.3"
TIME_LIMIT_EXCEEDED_MESSAGE = "**time limit exceeded**"
DEFAULT_TIME_LIMIT_SECONDS = 12.0
_PATTERN_WILDCARDS = frozenset({"_", "?", ".", "*"})
_PHRASE_WILDCARDS = frozenset({"?", "*"})

# 32-bit fixed-precision integer arithmetic coder constants (Witten, Neal & Cleary 1987;
# Howard & Vitter 1994; see References/Arithmetic coding.md).
_AC_PRECISION = 32
_AC_WHOLE = 1 << _AC_PRECISION
_AC_HALF = _AC_WHOLE >> 1
_AC_QUARTER = _AC_HALF >> 1
_AC_THREE_QUARTERS = _AC_QUARTER * 3
_AC_MASK = _AC_WHOLE - 1
# Cap total cumulative frequency at 2^15 so span * total <= 2^47 (safe in 64-bit unsigned C++).
_AC_MAX_TOTAL_FREQ = 1 << 15

# English letters ordered by dictionary frequency so common letters map to the smallest primes.
_FREQ_LETTERS = "esianrtolcdugpmhbyfvkwzxjq"
_FIRST_PRIMES: tuple[int, ...] = (
    2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41,
    43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101,
    103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167,
    173, 179, 181, 191, 193, 197, 199, 211, 223, 227, 229, 233, 239,
    241, 251, 257, 263, 269, 271, 277, 281, 283, 293, 307, 311, 313, 317,
)
_ASCII_PRIME_SET: frozenset[int] = frozenset(_FIRST_PRIMES[:26])
_ASCII_PRIME_PAIRS: frozenset[int] = frozenset(
    _FIRST_PRIMES[i] * _FIRST_PRIMES[j] for i in range(26) for j in range(i, 26)
)


@dataclass
class AnagramResult:
    anagrams: list[str]
    timed_out: bool = False
    cancelled: bool = False
    truncated: bool = False
    elapsed_seconds: float = 0.0
    nodes_visited: int = 0
    words_decoded: int = 0

    def format_lines(self) -> list[str]:
        lines = list(self.anagrams)
        if self.timed_out:
            lines.append(TIME_LIMIT_EXCEEDED_MESSAGE)
        return lines

    def format_text(self) -> str:
        return "\n".join(self.format_lines())


def normalize_letter_text(text: str, *, fold_accents: bool = False) -> str:
    if fold_accents:
        text = "".join(
            ch
            for ch in unicodedata.normalize("NFKD", text)
            if not unicodedata.combining(ch)
        )
    return text.casefold()


def parse_phrase(phrase: str, *, fold_accents: bool = False) -> tuple[Counter[str], int, int]:
    """Return (letter_counts, wildcard_count, total_letters)."""
    counts: Counter[str] = Counter()
    wildcards = 0
    total = 0

    norm_phrase = normalize_letter_text(phrase, fold_accents=fold_accents)
    for ch in norm_phrase:
        if ch in _PHRASE_WILDCARDS:
            wildcards += 1
            total += 1
        elif ch.isalpha():
            counts[ch] += 1
            total += 1

    return counts, wildcards, total


def parse_word_lengths(spec: str | Sequence[int] | None) -> list[int] | None:
    if spec is None:
        return None
    if not isinstance(spec, str):
        lengths = [int(v) for v in spec]
        if not lengths:
            return None
        if any(v <= 0 for v in lengths):
            raise ValueError("All word lengths must be positive integers.")
        return lengths

    cleaned = spec.strip()
    if not cleaned:
        return None

    # Allow formats such as "4, 5", "4 5", "(4,5)", or "4-5".
    tokens = [tok for tok in re.split(r"[\s,;:/()\[\]-]+", cleaned) if tok]
    if not tokens:
        return None

    lengths = []
    for tok in tokens:
        if not tok.isdigit():
            raise ValueError(f"Invalid word length token: {tok!r}")
        val = int(tok)
        if val <= 0:
            raise ValueError("All word lengths must be positive integers.")
        lengths.append(val)
    return lengths


def parse_pattern(
    pattern: str | None,
    word_lengths: list[int] | None,
    total_letters: int,
    *,
    fold_accents: bool = False,
) -> tuple[list[list[str | None]] | None, list[int] | None]:
    """Parse a positional crossword mask (e.g. '_a__ ____' or '?a?').

    Returns (parsed_pattern_words, resolved_word_lengths).
    """
    if pattern is None:
        return None, word_lengths

    stripped = pattern.strip()
    if not stripped:
        return None, word_lengths

    raw_parts = stripped.split()
    parsed_parts: list[list[str | None]] = []

    for part in raw_parts:
        slots: list[str | None] = []
        for ch in part:
            if ch in _PATTERN_WILDCARDS:
                slots.append(None)
            else:
                norm_ch = normalize_letter_text(ch, fold_accents=fold_accents)
                if not norm_ch.isalpha() or len(norm_ch) != 1:
                    raise ValueError(
                        f"Invalid pattern character {ch!r}. Use letters or _ / ? / . / * for unknowns."
                    )
                slots.append(norm_ch)
        if not slots:
            raise ValueError("Empty word slot in pattern.")
        parsed_parts.append(slots)

    if len(parsed_parts) > 1:
        pattern_lengths = [len(p) for p in parsed_parts]
        if word_lengths is not None and word_lengths != pattern_lengths:
            raise ValueError(
                f"Pattern word lengths {pattern_lengths} do not match specified word lengths {word_lengths}."
            )
        if sum(pattern_lengths) != total_letters:
            raise ValueError(
                f"Pattern length ({sum(pattern_lengths)}) does not match input letter count ({total_letters})."
            )
        return parsed_parts, pattern_lengths

    single_slots = parsed_parts[0]
    if word_lengths is not None:
        expected_total = sum(word_lengths)
        if len(single_slots) != expected_total:
            raise ValueError(
                f"Pattern length ({len(single_slots)}) does not match sum of word lengths ({expected_total})."
            )
        sliced: list[list[str | None]] = []
        offset = 0
        for length in word_lengths:
            sliced.append(single_slots[offset : offset + length])
            offset += length
        return sliced, word_lengths

    if len(single_slots) != total_letters:
        raise ValueError(
            f"Pattern length ({len(single_slots)}) must match input letter count ({total_letters}), "
            "or include spaces to separate multi-word slots."
        )
    return [single_slots], [len(single_slots)]


@dataclass
class _PreparedQuery:
    counts: Counter[str]
    wildcards: int
    total_letters: int
    resolved_lengths: list[int] | None
    slots: list[str | None] | None


def _prepare_query(
    phrase: str,
    *,
    word_count: int,
    fold_accents: bool,
    word_lengths: str | Sequence[int] | None,
    pattern: str | None,
    checking_letters: str | None,
    required_letters: str | None,
    min_word_length: int,
    max_words: int | None,
) -> _PreparedQuery | None:
    if min_word_length < 1:
        raise ValueError("min_word_length must be at least 1.")
    if max_words is not None and max_words < 1:
        raise ValueError("max_words must be at least 1.")

    counts, wildcards, total_letters = parse_phrase(phrase, fold_accents=fold_accents)
    if total_letters == 0 or word_count == 0:
        return None

    parsed_lengths = parse_word_lengths(word_lengths)
    parsed_pattern, resolved_lengths = parse_pattern(
        pattern,
        parsed_lengths,
        total_letters,
        fold_accents=fold_accents,
    )
    # A crossword pattern fixes word boundaries. Checking letters constrain
    # the same positions across the entire answer, independent of its breaks.
    slots: list[str | None] | None = None
    if checking_letters:
        if parsed_pattern is not None:
            raise ValueError("Use either checking_letters or pattern.")
        checks = normalize_letter_text(checking_letters, fold_accents=fold_accents)
        if len(checks) != total_letters:
            raise ValueError(f"Checking letters must contain exactly {total_letters} slots.")
        slots = [ch if ch.isalpha() else None for ch in checks]
    elif parsed_pattern is not None:
        slots = [ch for part in parsed_pattern for ch in part]

    if resolved_lengths is not None:
        if sum(resolved_lengths) != total_letters:
            raise ValueError(
                f"Sum of word lengths ({sum(resolved_lengths)}) does not match input letter count ({total_letters})."
            )
        if min(resolved_lengths) < min_word_length or (
            max_words is not None and len(resolved_lengths) > max_words
        ):
            return None

    required = Counter(ch for ch in slots if ch is not None) if slots else Counter()
    if required_letters:
        req_counts, req_wildcards, _ = parse_phrase(
            required_letters, fold_accents=fold_accents
        )
        if req_wildcards > 0:
            raise ValueError("Required letters cannot contain wildcards.")
        required |= req_counts
    # One known letter may satisfy both the mask and a required-letter count.
    for ch, deficit in (required - counts).items():
        if deficit > wildcards:
            return None
        counts[ch] += deficit
        wildcards -= deficit

    if total_letters < min_word_length:
        return None

    return _PreparedQuery(
        counts=counts,
        wildcards=wildcards,
        total_letters=total_letters,
        resolved_lengths=resolved_lengths,
        slots=slots,
    )


def _dictionary_entries(
    words: Iterable[str], *, fold_accents: bool
) -> list[tuple[str, str]]:
    entries: dict[str, str] = {}
    for raw_word in words:
        cleaned = raw_word.strip()
        if not cleaned:
            continue
        norm = normalize_letter_text(cleaned, fold_accents=fold_accents)
        if not norm.isalpha():
            continue
        existing = entries.get(norm)
        if existing is None or (existing != norm and cleaned == norm):
            entries[norm] = cleaned
    return sorted(entries.items())


def _unsigned_array_type(maximum: int) -> str:
    for typecode in ("B", "H", "I", "Q"):
        if maximum.bit_length() <= array(typecode).itemsize * 8:
            return typecode
    raise OverflowError("Value does not fit in an unsigned array.")


def _compact_offsets(offsets: array) -> array:
    code = _unsigned_array_type(offsets[-1])
    return offsets if offsets.typecode == code else array(code, offsets)


def _first_n_primes(count: int) -> tuple[int, ...]:
    if count <= len(_FIRST_PRIMES):
        return _FIRST_PRIMES[:count]
    primes = list(_FIRST_PRIMES)
    candidate = primes[-1] + 2
    while len(primes) < count:
        is_prime = True
        for p in primes:
            if p * p > candidate:
                break
            if candidate % p == 0:
                is_prime = False
                break
        if is_prime:
            primes.append(candidate)
        candidate += 2
    return tuple(primes)


def _build_cumulative_frequencies(freqs: list[int]) -> list[int]:
    """Scale non-zero symbol counts to fit _AC_MAX_TOTAL_FREQ while keeping positive probability >= 1."""
    total = sum(freqs)
    if total == 0:
        return list(range(len(freqs) + 1))
    if total > _AC_MAX_TOTAL_FREQ:
        nonzero = sum(1 for f in freqs if f > 0)
        budget = max(1, _AC_MAX_TOTAL_FREQ - nonzero)
        freqs = [max(1, (f * budget) // total) if f > 0 else 0 for f in freqs]
    cum = [0]
    running = 0
    for f in freqs:
        running += f
        cum.append(running)
    return cum


def arithmetic_encode_symbols(
    symbols: Sequence[int],
    cum_flat: array,
    stride: int,
    order: int = 0,
) -> tuple[int, int]:
    """Arithmetic-encode a terminated symbol sequence into (packed_bits_int, bit_length).

    Implements 32-bit fixed-precision interval subdivision with E1/E2/E3 renormalization
    and shortest-dyadic-subinterval termination (References/Arithmetic coding.md).
    """
    low = 0
    high = _AC_MASK
    pending = 0
    code = 0
    blen = 0
    ctx_offset = 0

    for sym in symbols:
        total = cum_flat[ctx_offset + stride - 1]
        c_low = cum_flat[ctx_offset + sym]
        c_high = cum_flat[ctx_offset + sym + 1]
        span = high - low + 1
        high = low + (span * c_high) // total - 1
        low = low + (span * c_low) // total

        while True:
            if high < _AC_HALF:
                run = 1 + pending
                code = (code << run) | ((1 << pending) - 1)
                blen += run
                pending = 0
                low <<= 1
                high = (high << 1) | 1
            elif low >= _AC_HALF:
                run = 1 + pending
                code = (code << run) | (1 << pending)
                blen += run
                pending = 0
                low = (low - _AC_HALF) << 1
                high = ((high - _AC_HALF) << 1) | 1
            elif low >= _AC_QUARTER and high < _AC_THREE_QUARTERS:
                pending += 1
                low = (low - _AC_QUARTER) << 1
                high = ((high - _AC_QUARTER) << 1) | 1
            else:
                break

        if order == 1:
            ctx_offset = sym * stride

    # Emit the shortest prefix whose dyadic interval [0.prefix000..., 0.prefix111...]
    # lies strictly within the final [low, high] interval.
    if pending == 0:
        if low == 0 and high == _AC_MASK:
            return code, blen
        if low == 0 and high >= _AC_HALF - 1:
            return code << 1, blen + 1
        if low <= _AC_HALF and high == _AC_MASK:
            return (code << 1) | 1, blen + 1

    pending += 1
    run = 1 + pending
    if low < _AC_QUARTER:
        code = (code << run) | ((1 << pending) - 1)
    else:
        code = (code << run) | (1 << pending)
    blen += run
    return code, blen


class ArithmeticDictionary:
    """Lossless arithmetic-compressed word store with O(1) random-access single-word decoding.

    All dictionary spellings (including proper-noun capitalisation and UTF-8 bytes)
    remain arithmetic-compressed in a packed bitstream. Only requested word IDs are
    arithmetic-decoded back into strings.
    """

    BLOCK_SIZE = 64

    def __init__(self, spellings: Sequence[str], *, order: int | None = None) -> None:
        self.word_count = len(spellings)
        self.decode_calls = 0

        if not spellings:
            self.order = 0
            self.num_syms = 1
            self.alphabet = b""
            self.cum_flat = array("H", [0, 1])
            self.block_offsets = array("I")
            self.bit_lengths = b""
            self.long_lengths: dict[int, int] = {}
            self.bitstream = b""
            return

        encoded_utf8 = [w.encode("utf-8") for w in spellings]
        present = bytearray(256)
        for raw in encoded_utf8:
            for b in raw:
                present[b] = 1
        unique_bytes = [b for b in range(256) if present[b]]
        # Symbol 0 is internal end-of-word (EOW); symbols 1..A are distinct UTF-8 bytes.
        self.alphabet = bytes(unique_bytes)
        byte_to_sym = array("H", [0] * 256)
        for idx, b in enumerate(unique_bytes):
            byte_to_sym[b] = idx + 1

        num_syms = len(unique_bytes) + 1
        self.num_syms = num_syms
        stride = num_syms + 1

        if order is None:
            self.order = 1 if len(spellings) >= 2000 and num_syms <= 96 else 0
        else:
            if order not in (0, 1):
                raise ValueError("Arithmetic model order must be 0 or 1.")
            self.order = order

        if self.order == 0:
            freqs = [0] * num_syms
            for raw in encoded_utf8:
                for b in raw:
                    freqs[byte_to_sym[b]] += 1
                freqs[0] += 1
            self.cum_flat = array("H", _build_cumulative_frequencies(freqs))
        else:
            ctx_freqs = [[0] * num_syms for _ in range(num_syms)]
            for raw in encoded_utf8:
                prev = 0
                for b in raw:
                    sym = byte_to_sym[b]
                    ctx_freqs[prev][sym] += 1
                    prev = sym
                ctx_freqs[prev][0] += 1
            flat_cum: list[int] = []
            for row in ctx_freqs:
                flat_cum.extend(_build_cumulative_frequencies(row))
            self.cum_flat = array("H", flat_cum)

        block_offsets = array("I")
        bit_lengths = bytearray(len(encoded_utf8))
        long_lengths: dict[int, int] = {}
        out_bytes = bytearray()
        acc = 0
        acc_bits = 0
        total_bits = 0
        cum_flat = self.cum_flat
        use_order = self.order
        block_mask = self.BLOCK_SIZE - 1

        for idx, raw in enumerate(encoded_utf8):
            if (idx & block_mask) == 0:
                block_offsets.append(total_bits)
            syms = [byte_to_sym[b] for b in raw]
            syms.append(0)
            wcode, blen = arithmetic_encode_symbols(syms, cum_flat, stride, use_order)
            if blen < 255:
                bit_lengths[idx] = blen
            else:
                bit_lengths[idx] = 255
                long_lengths[idx] = blen
            acc = (acc << blen) | wcode
            acc_bits += blen
            while acc_bits >= 8:
                acc_bits -= 8
                out_bytes.append((acc >> acc_bits) & 0xFF)
            if acc_bits:
                acc &= (1 << acc_bits) - 1
            total_bits += blen

        if acc_bits:
            out_bytes.append((acc << (8 - acc_bits)) & 0xFF)

        self.block_offsets = block_offsets
        self.bit_lengths = bytes(bit_lengths)
        self.long_lengths = long_lengths
        self.bitstream = bytes(out_bytes)

    @property
    def model_bytes(self) -> int:
        # 8-byte header (word_count, order, num_syms, block_size) + alphabet + cumulative tables
        return 8 + len(self.alphabet) + len(self.cum_flat) * self.cum_flat.itemsize

    @property
    def directory_bytes(self) -> int:
        return (
            len(self.block_offsets) * self.block_offsets.itemsize
            + len(self.bit_lengths)
            + len(self.long_lengths) * 8
        )

    @property
    def bitstream_bytes(self) -> int:
        return len(self.bitstream)

    @property
    def storage_bytes(self) -> int:
        return self.model_bytes + self.directory_bytes + self.bitstream_bytes

    def decode(self, word_id: int) -> str:
        """Arithmetic-decode a single word by 0-based lexical rank without touching other entries."""
        if word_id < 0 or word_id >= self.word_count:
            raise IndexError(f"word_id {word_id} out of range for {self.word_count} words.")
        self.decode_calls += 1

        block = word_id >> 6  # BLOCK_SIZE == 64
        base_idx = block << 6
        bit_lengths = self.bit_lengths
        long_lengths = self.long_lengths
        bit_start = self.block_offsets[block]
        if not long_lengths:
            bit_start += sum(bit_lengths[base_idx:word_id])
            blen = bit_lengths[word_id]
        else:
            for i in range(base_idx, word_id):
                bl = bit_lengths[i]
                bit_start += long_lengths[i] if bl == 255 else bl
            bl = bit_lengths[word_id]
            blen = long_lengths[word_id] if bl == 255 else bl
        bit_end = bit_start + blen

        stream = self.bitstream
        stream_len = len(stream)

        # Prime the 32-bit decoder register from [bit_start, bit_end), zero-padded past bit_end.
        byte_pos = bit_start >> 3
        bit_off = bit_start & 7
        raw48 = 0
        for j in range(6):
            raw48 <<= 8
            if byte_pos + j < stream_len:
                raw48 |= stream[byte_pos + j]
        value = (raw48 >> (16 - bit_off)) & _AC_MASK
        if blen < _AC_PRECISION:
            value &= _AC_MASK ^ ((1 << (_AC_PRECISION - blen)) - 1)
        pos = bit_start + _AC_PRECISION

        low = 0
        high = _AC_MASK
        ctx_offset = 0
        stride = self.num_syms + 1
        cum_flat = self.cum_flat
        alphabet = self.alphabet
        order = self.order
        out = bytearray()

        while True:
            total = cum_flat[ctx_offset + stride - 1]
            span = high - low + 1
            scaled = ((value - low + 1) * total - 1) // span
            sym = bisect_right(cum_flat, scaled, ctx_offset, ctx_offset + stride) - ctx_offset - 1
            if sym == 0:
                break
            out.append(alphabet[sym - 1])
            high = low + (span * cum_flat[ctx_offset + sym + 1]) // total - 1
            low = low + (span * cum_flat[ctx_offset + sym]) // total

            while True:
                if high < _AC_HALF:
                    pass
                elif low >= _AC_HALF:
                    value -= _AC_HALF
                    low -= _AC_HALF
                    high -= _AC_HALF
                elif low >= _AC_QUARTER and high < _AC_THREE_QUARTERS:
                    value -= _AC_QUARTER
                    low -= _AC_QUARTER
                    high -= _AC_QUARTER
                else:
                    break
                low <<= 1
                high = (high << 1) | 1
                value <<= 1
                if pos < bit_end:
                    b_idx = pos >> 3
                    if b_idx < stream_len:
                        value |= (stream[b_idx] >> (7 - (pos & 7))) & 1
                    pos += 1

            if order == 1:
                ctx_offset = sym * stride

        return out.decode("utf-8")


class CompactNumericIndex:
    """Separate numeric anagram search keys stored without spellings.

    Groups lexically sorted word IDs by their up-to-3-letter prefix and stores only
    the frequency-ordered prime product of the remaining suffix as a base-128 varint.
    """

    def __init__(self, norms: Sequence[str]) -> None:
        self.word_count = len(norms)
        extra_chars = sorted({ch for w in norms for ch in w if ch not in _FREQ_LETTERS})
        self.letters = _FREQ_LETTERS + "".join(extra_chars)
        self.num_letters = len(self.letters)
        self.primes = _first_n_primes(self.num_letters)

        if self.num_letters == 26:
            self.prime_set = _ASCII_PRIME_SET
            self.prime_pairs = _ASCII_PRIME_PAIRS
        else:
            self.prime_set = frozenset(self.primes)
            self.prime_pairs = frozenset(
                self.primes[i] * self.primes[j]
                for i in range(self.num_letters)
                for j in range(i, self.num_letters)
            )

        char_to_idx = {ch: i for i, ch in enumerate(self.letters)}
        sentinel = 0xFF if self.num_letters <= 254 else 0xFFFF
        self.sentinel = sentinel
        col_code = "B" if self.num_letters <= 254 else "H"

        b_c0 = array(col_code)
        b_c1 = array(col_code)
        b_c2 = array(col_code)
        b_word_start = array("I")
        b_byte_start = array("I")
        varints = bytearray()
        c0_first_bucket = array("I", [0xFFFFFFFF] * self.num_letters)
        c0_last_bucket = array("I", [0] * self.num_letters)
        primes = self.primes

        prev_prefix: str | None = None
        for wid, w in enumerate(norms):
            pref = w[:3]
            if pref != prev_prefix:
                prev_prefix = pref
                b_idx = len(b_c0)
                idx0 = char_to_idx[pref[0]]
                if c0_first_bucket[idx0] == 0xFFFFFFFF:
                    c0_first_bucket[idx0] = b_idx
                c0_last_bucket[idx0] = b_idx + 1
                b_c0.append(idx0)
                b_c1.append(char_to_idx[pref[1]] if len(pref) >= 2 else sentinel)
                b_c2.append(char_to_idx[pref[2]] if len(pref) >= 3 else sentinel)
                b_word_start.append(wid)
                b_byte_start.append(len(varints))

            prod_val = 1
            for ch in w[3:]:
                prod_val *= primes[char_to_idx[ch]]
            while prod_val >= 0x80:
                varints.append((prod_val & 0x7F) | 0x80)
                prod_val >>= 7
            varints.append(prod_val)

        b_word_start.append(len(norms))
        b_byte_start.append(len(varints))

        self.b_c0 = b_c0
        self.b_c1 = b_c1
        self.b_c2 = b_c2
        self.b_word_start = b_word_start
        self.b_byte_start = b_byte_start
        self.c0_first_bucket = c0_first_bucket
        self.c0_last_bucket = c0_last_bucket
        self.varints = bytes(varints)

    @property
    def storage_bytes(self) -> int:
        return (
            len(self.b_c0) * self.b_c0.itemsize * 3
            + len(self.b_word_start) * self.b_word_start.itemsize
            + len(self.b_byte_start) * self.b_byte_start.itemsize
            + len(self.c0_first_bucket) * self.c0_first_bucket.itemsize * 2
            + len(self.varints)
        )

    def omega(self, value: int) -> int:
        """Count prime factors of value with multiplicity."""
        if value == 1:
            return 0
        if value in self.prime_set:
            return 1
        if value in self.prime_pairs:
            return 2
        count = 0
        for p in self.primes:
            if p * p > value:
                break
            while value % p == 0:
                value //= p
                count += 1
        if value > 1:
            count += 1
        return count

    def omega_bounded(self, value: int, limit: int) -> int:
        """Return prime factor multiplicity of value if <= limit, else -1."""
        if value == 1:
            return 0
        if limit <= 0:
            return -1
        if value in self.prime_set:
            return 1
        if limit == 1:
            return -1
        if value in self.prime_pairs:
            return 2
        if limit == 2:
            return -1
        count = 0
        for p in self.primes:
            if p * p > value:
                break
            while value % p == 0:
                value //= p
                count += 1
                if count > limit:
                    return -1
        if value > 1:
            count += 1
        return count if count <= limit else -1


class WordTree:
    """Anagram solver using an arithmetic-compressed dictionary and numeric search keys.

    All dictionary spellings remain arithmetic-encoded in memory; numeric matching
    determines candidate and winning word IDs, and only matched answers are decoded.
    """

    def __init__(self, words: Iterable[str] = (), *, fold_accents: bool = False) -> None:
        self.fold_accents = fold_accents
        entries = _dictionary_entries(words, fold_accents=self.fold_accents)
        self.word_count = len(entries)
        norms = [norm for norm, _ in entries]
        displays = [display for _, display in entries]
        self.max_word_length = max((len(norm) for norm in norms), default=0)
        self.dictionary = ArithmeticDictionary(displays)
        self.search_index = CompactNumericIndex(norms)

    @property
    def compressed_dictionary_bytes(self) -> int:
        return self.dictionary.storage_bytes

    @property
    def search_index_bytes(self) -> int:
        return self.search_index.storage_bytes

    @property
    def storage_bytes(self) -> int:
        """Combined byte footprint of the arithmetic-compressed dictionary and numeric search keys."""
        return self.dictionary.storage_bytes + self.search_index.storage_bytes

    @property
    def index_array_bytes(self) -> int:
        return self.storage_bytes

    def decode_word(self, word_id: int) -> str:
        return self.dictionary.decode(word_id)

    def find_anagrams(
        self,
        phrase: str,
        *,
        word_lengths: str | Sequence[int] | None = None,
        pattern: str | None = None,
        checking_letters: str | None = None,
        required_letters: str | None = None,
        min_word_length: int = 1,
        max_words: int | None = None,
        unique_word_sets: bool = True,
        time_limit: float | None = DEFAULT_TIME_LIMIT_SECONDS,
        max_results: int | None = None,
        cancel_event: threading.Event | None = None,
        on_result: Callable[[str], None] | None = None,
    ) -> AnagramResult:
        start_time = time.perf_counter()
        prepared = _prepare_query(
            phrase,
            word_count=self.word_count,
            fold_accents=self.fold_accents,
            word_lengths=word_lengths,
            pattern=pattern,
            checking_letters=checking_letters,
            required_letters=required_letters,
            min_word_length=min_word_length,
            max_words=max_words,
        )
        if prepared is None:
            return AnagramResult(anagrams=[], elapsed_seconds=time.perf_counter() - start_time)

        counts = prepared.counts
        wildcards = prepared.wildcards
        total_letters = prepared.total_letters
        resolved_lengths = prepared.resolved_lengths
        slots = prepared.slots

        deadline = (
            start_time + time_limit
            if time_limit is not None and time_limit > 0
            else None
        )

        results: list[str] = []
        nodes_visited = 0
        scan_steps = 0
        timed_out = False
        cancelled = False
        truncated = False
        stop_search = False

        def should_stop() -> bool:
            nonlocal cancelled, timed_out, stop_search
            if cancel_event is not None and cancel_event.is_set():
                cancelled = stop_search = True
            elif deadline is not None and time.perf_counter() >= deadline:
                timed_out = stop_search = True
            return stop_search

        if should_stop():
            return AnagramResult(
                anagrams=[],
                timed_out=timed_out,
                cancelled=cancelled,
                truncated=truncated,
                elapsed_seconds=time.perf_counter() - start_time,
                nodes_visited=0,
                words_decoded=0,
            )

        num_idx = self.search_index
        ac_dict = self.dictionary
        letters = num_idx.letters
        primes = num_idx.primes
        avail = [0] * num_idx.num_letters
        budget = 1
        active_c0: list[int] = []
        for ch, cnt in counts.items():
            idx = letters.find(ch)
            if idx < 0:
                # Phrase includes a real letter absent from the entire dictionary.
                return AnagramResult(
                    anagrams=[],
                    elapsed_seconds=time.perf_counter() - start_time,
                    nodes_visited=1,
                    words_decoded=0,
                )
            avail[idx] = cnt
            active_c0.append(idx)
            budget *= primes[idx] ** cnt

        allowed_lengths = set(resolved_lengths) if resolved_lengths is not None else None
        min_cand_len = min(resolved_lengths) if resolved_lengths is not None else min_word_length
        max_cand_len = max(resolved_lengths) if resolved_lengths is not None else total_letters

        # Filter candidate words numerically across eligible 3-letter prefix buckets.
        nodes_visited += 1
        b_c0 = num_idx.b_c0
        b_c1 = num_idx.b_c1
        b_c2 = num_idx.b_c2
        b_word_start = num_idx.b_word_start
        b_byte_start = num_idx.b_byte_start
        varints = num_idx.varints
        prime_set = num_idx.prime_set
        prime_pairs = num_idx.prime_pairs
        sentinel = num_idx.sentinel
        n_buckets = len(b_c0)

        if wildcards == 0:
            ranges: list[tuple[int, int]] = []
            for idx0 in active_c0:
                start_b = num_idx.c0_first_bucket[idx0]
                if start_b != 0xFFFFFFFF:
                    ranges.append((start_b, num_idx.c0_last_bucket[idx0]))
            ranges.sort()
        else:
            ranges = [(0, n_buckets)]

        # Each candidate tuple: (word_id, word_len, full_prime, c0, c1, c2)
        all_candidates: list[tuple[int, int, int, int, int, int]] = []

        for range_start, range_end in ranges:
            for b in range(range_start, range_end):
                scan_steps += 1
                if (scan_steps & 511) == 0 and should_stop():
                    break

                c0 = b_c0[b]
                c1 = b_c1[b]
                c2 = b_c2[b]
                deficit = 0 if avail[c0] > 0 else 1
                if deficit > wildcards:
                    continue

                if c1 == sentinel:
                    if (
                        min_cand_len <= 1 <= max_cand_len
                        and (allowed_lengths is None or 1 in allowed_lengths)
                    ):
                        wid = b_word_start[b]
                        all_candidates.append((wid, 1, primes[c0], c0, -1, -1))
                    continue

                need1 = 2 if c1 == c0 else 1
                if avail[c1] < need1:
                    deficit += 1
                    if deficit > wildcards:
                        continue

                if c2 == sentinel:
                    if (
                        min_cand_len <= 2 <= max_cand_len
                        and (allowed_lengths is None or 2 in allowed_lengths)
                    ):
                        wid = b_word_start[b]
                        all_candidates.append((wid, 2, primes[c0] * primes[c1], c0, c1, -1))
                    continue

                if max_cand_len < 3:
                    continue
                need2 = 1 + (1 if c2 == c0 else 0) + (1 if c2 == c1 else 0)
                if avail[c2] < need2:
                    deficit += 1
                    if deficit > wildcards:
                        continue

                pref_prime = primes[c0] * primes[c1] * primes[c2]
                rem_wild = wildcards - deficit
                rem_budget = (
                    budget // pref_prime
                    if deficit == 0
                    else budget // gcd(budget, pref_prime)
                )

                wid = b_word_start[b]
                wid_end = b_word_start[b + 1]
                pos = b_byte_start[b]

                if rem_wild == 0:
                    while wid < wid_end:
                        tprime = varints[pos]
                        pos += 1
                        if tprime >= 0x80:
                            tprime &= 0x7F
                            shift = 7
                            while True:
                                byte = varints[pos]
                                pos += 1
                                if byte < 0x80:
                                    tprime |= byte << shift
                                    break
                                tprime |= (byte & 0x7F) << shift
                                shift += 7
                        if rem_budget % tprime == 0:
                            wlen = 3 + num_idx.omega(tprime)
                            if (
                                min_cand_len <= wlen <= max_cand_len
                                and (allowed_lengths is None or wlen in allowed_lengths)
                            ):
                                all_candidates.append((wid, wlen, pref_prime * tprime, c0, c1, c2))
                        wid += 1
                else:
                    max_p = primes[-1] ** rem_wild
                    while wid < wid_end:
                        tprime = varints[pos]
                        pos += 1
                        if tprime >= 0x80:
                            tprime &= 0x7F
                            shift = 7
                            while True:
                                byte = varints[pos]
                                pos += 1
                                if byte < 0x80:
                                    tprime |= byte << shift
                                    break
                                tprime |= (byte & 0x7F) << shift
                                shift += 7
                        g = gcd(rem_budget, tprime)
                        q = tprime // g
                        if q == 1:
                            ok = True
                        elif rem_wild == 1:
                            ok = q in prime_set
                        elif rem_wild == 2:
                            ok = (q in prime_set) or (q in prime_pairs)
                        else:
                            ok = q <= max_p and num_idx.omega_bounded(q, rem_wild) >= 0
                        if ok:
                            wlen = 3 + num_idx.omega(tprime)
                            if (
                                min_cand_len <= wlen <= max_cand_len
                                and (allowed_lengths is None or wlen in allowed_lengths)
                            ):
                                all_candidates.append((wid, wlen, pref_prime * tprime, c0, c1, c2))
                        wid += 1
            if stop_search:
                break

        if stop_search or not all_candidates:
            return AnagramResult(
                anagrams=results,
                timed_out=timed_out,
                cancelled=cancelled,
                truncated=truncated,
                elapsed_seconds=time.perf_counter() - start_time,
                nodes_visited=nodes_visited,
                words_decoded=0,
            )

        decoded_display: dict[int, str] = {}
        decoded_norm: dict[int, str] = {}
        words_decoded = 0

        def decode_display(wid: int) -> str:
            nonlocal words_decoded
            cached = decoded_display.get(wid)
            if cached is None:
                cached = ac_dict.decode(wid)
                decoded_display[wid] = cached
                words_decoded += 1
            return cached

        def decode_normalized(wid: int) -> str:
            cached = decoded_norm.get(wid)
            if cached is None:
                cached = normalize_letter_text(decode_display(wid), fold_accents=self.fold_accents)
                decoded_norm[wid] = cached
            return cached

        # Precompute slot character -> prime mapping when positional slots are active.
        slot_chars: list[str | None] | None = slots
        slot_primes: list[int] | None = None
        if slot_chars is not None:
            slot_primes = []
            for s_ch in slot_chars:
                if s_ch is None:
                    slot_primes.append(0)
                else:
                    s_idx = letters.find(s_ch)
                    if s_idx < 0:
                        return AnagramResult(
                            anagrams=[],
                            elapsed_seconds=time.perf_counter() - start_time,
                            nodes_visited=nodes_visited,
                            words_decoded=0,
                        )
                    slot_primes.append(primes[s_idx])

        def matches_slots(
            offset: int, wid: int, wlen: int, wprime: int, c0: int, c1: int, c2: int
        ) -> bool:
            assert slot_chars is not None and slot_primes is not None
            s0 = slot_chars[offset]
            if s0 is not None and s0 != letters[c0]:
                return False
            if wlen >= 2:
                s1 = slot_chars[offset + 1]
                if s1 is not None and s1 != letters[c1]:
                    return False
            if wlen >= 3:
                s2 = slot_chars[offset + 2]
                if s2 is not None and s2 != letters[c2]:
                    return False
            if wlen >= 4:
                need_tail_decode = False
                tprime = wprime // (primes[c0] * primes[c1] * primes[c2])
                for k in range(3, wlen):
                    sp = slot_primes[offset + k]
                    if sp:
                        if tprime % sp != 0:
                            return False
                        need_tail_decode = True
                if need_tail_decode:
                    norm_word = decode_normalized(wid)
                    for k in range(3, wlen):
                        sk = slot_chars[offset + k]
                        if sk is not None and norm_word[k] != sk:
                            return False
            return True

        seen_word_sets: set[tuple[int, ...]] | None = (
            set()
            if unique_word_sets and (resolved_lengths is not None or slots is not None)
            else None
        )
        enforce_monotonic_id = (
            unique_word_sets and resolved_lengths is None and slots is None
        )
        chosen_ids: list[int] = []

        def emit_chosen() -> None:
            nonlocal truncated, stop_search
            if seen_word_sets is not None:
                key = tuple(sorted(chosen_ids))
                if key in seen_word_sets:
                    return
                seen_word_sets.add(key)
            text = " ".join(decode_display(wid) for wid in chosen_ids)
            results.append(text)
            if on_result is not None:
                on_result(text)
                should_stop()
            if max_results is not None and len(results) >= max_results:
                truncated = True
                stop_search = True

        # Fast specialized DFS for the common exact-budget (no wildcards, no positional mask) paths.
        if wildcards == 0 and slots is None and max_words is None:
            if resolved_lengths is not None:
                n_slots = len(resolved_lengths)
                by_len: dict[int, list[tuple[int, int]]] = {}
                for wid, wlen, wprime, _, _, _ in all_candidates:
                    by_len.setdefault(wlen, []).append((wid, wprime))

                def dfs_fixed_exact(slot_idx: int, rem_b: int) -> None:
                    nonlocal nodes_visited
                    if stop_search:
                        return
                    if (nodes_visited & 511) == 0 and should_stop():
                        return
                    nodes_visited += 1
                    tlen = resolved_lengths[slot_idx]
                    for wid, wprime in by_len.get(tlen, ()):
                        if stop_search:
                            return
                        if rem_b % wprime == 0:
                            chosen_ids.append(wid)
                            if slot_idx + 1 == n_slots:
                                emit_chosen()
                            else:
                                dfs_fixed_exact(slot_idx + 1, rem_b // wprime)
                            chosen_ids.pop()

                dfs_fixed_exact(0, budget)
            elif enforce_monotonic_id:
                compact_cands = [
                    (wid, wlen, wprime)
                    for wid, wlen, wprime, _, _, _ in all_candidates
                    if wlen >= min_word_length
                ]

                def dfs_monotonic_exact(
                    sub_cands: list[tuple[int, int, int]], rem_b: int, rem_len: int
                ) -> None:
                    nonlocal nodes_visited
                    if stop_search:
                        return
                    if (nodes_visited & 511) == 0 and should_stop():
                        return
                    nodes_visited += 1
                    for idx in range(len(sub_cands)):
                        if stop_search:
                            return
                        wid, wlen, wprime = sub_cands[idx]
                        rem_after = rem_len - wlen
                        if rem_after == 0:
                            chosen_ids.append(wid)
                            emit_chosen()
                            chosen_ids.pop()
                        elif rem_after >= min_word_length:
                            next_b = rem_b // wprime
                            nxt = [
                                c
                                for c in sub_cands[idx:]
                                if c[1] <= rem_after and next_b % c[2] == 0
                            ]
                            if nxt:
                                chosen_ids.append(wid)
                                dfs_monotonic_exact(nxt, next_b, rem_after)
                                chosen_ids.pop()

                if compact_cands:
                    dfs_monotonic_exact(compact_cands, budget, total_letters)
            else:
                compact_cands = [
                    (wid, wlen, wprime)
                    for wid, wlen, wprime, _, _, _ in all_candidates
                    if wlen >= min_word_length
                ]

                def dfs_perm_exact(
                    sub_cands: list[tuple[int, int, int]], rem_b: int, rem_len: int
                ) -> None:
                    nonlocal nodes_visited
                    if stop_search:
                        return
                    if (nodes_visited & 511) == 0 and should_stop():
                        return
                    nodes_visited += 1
                    for wid, wlen, wprime in sub_cands:
                        if stop_search:
                            return
                        rem_after = rem_len - wlen
                        if rem_after == 0:
                            chosen_ids.append(wid)
                            emit_chosen()
                            chosen_ids.pop()
                        elif rem_after >= min_word_length:
                            next_b = rem_b // wprime
                            nxt = [
                                c for c in sub_cands if c[1] <= rem_after and next_b % c[2] == 0
                            ]
                            if nxt:
                                chosen_ids.append(wid)
                                dfs_perm_exact(nxt, next_b, rem_after)
                                chosen_ids.pop()

                if compact_cands:
                    dfs_perm_exact(compact_cands, budget, total_letters)
        else:
            # General solver supporting wildcards, positional patterns, checking letters, and max_words.
            def dfs_general(
                sub_cands: list[tuple[int, int, int, int, int, int]],
                word_idx: int,
                rem_b: int,
                rem_w: int,
                rem_len: int,
            ) -> None:
                nonlocal nodes_visited
                if stop_search:
                    return
                if (nodes_visited & 511) == 0 and should_stop():
                    return
                nodes_visited += 1

                if resolved_lengths is not None:
                    target_len: int | None = resolved_lengths[word_idx]
                elif max_words is not None and word_idx == max_words - 1:
                    target_len = rem_len
                else:
                    target_len = None

                offset = total_letters - rem_len

                for idx, (wid, wlen, wprime, c0, c1, c2) in enumerate(sub_cands):
                    if stop_search:
                        return
                    if target_len is not None:
                        if wlen != target_len:
                            continue
                    else:
                        if wlen < min_word_length or wlen > rem_len:
                            continue
                        if 0 < (rem_len - wlen) < min_word_length:
                            continue

                    if rem_w == 0:
                        if rem_b % wprime != 0:
                            continue
                        next_b = rem_b // wprime
                        next_w = 0
                    else:
                        g = gcd(rem_b, wprime)
                        q = wprime // g
                        deficit = num_idx.omega_bounded(q, rem_w)
                        if deficit < 0:
                            continue
                        next_b = rem_b // g
                        next_w = rem_w - deficit

                    if slot_chars is not None and not matches_slots(
                        offset, wid, wlen, wprime, c0, c1, c2
                    ):
                        continue

                    rem_after = rem_len - wlen
                    chosen_ids.append(wid)
                    if rem_after == 0:
                        if resolved_lengths is None or len(chosen_ids) == len(resolved_lengths):
                            emit_chosen()
                    elif max_words is None or len(chosen_ids) < max_words:
                        source = sub_cands[idx:] if enforce_monotonic_id else all_candidates
                        if next_w == 0:
                            nxt = [
                                c
                                for c in source
                                if c[1] <= rem_after and next_b % c[2] == 0
                            ]
                        else:
                            nxt = [c for c in source if c[1] <= rem_after]
                        if nxt:
                            dfs_general(nxt, word_idx + 1, next_b, next_w, rem_after)
                    chosen_ids.pop()

            dfs_general(all_candidates, 0, budget, wildcards, total_letters)

        return AnagramResult(
            anagrams=results,
            timed_out=timed_out,
            cancelled=cancelled,
            truncated=truncated,
            elapsed_seconds=time.perf_counter() - start_time,
            nodes_visited=nodes_visited,
            words_decoded=words_decoded,
        )


# Explicit alias for the true arithmetic-compressed solver.
ArithmeticWordTree = WordTree


class _PackedIntervalIndex:
    """Packed cumulative rank intervals for a uniform distribution over dictionary words.

    Retained from PyAna 1.0.2 as a benchmark and rank-returning search structure
    (used by the native C++/K10 and CUDA kernels). Note that this structure assigns
    each word uniform mass rather than entropy-compressing spellings.
    """

    def __init__(self, entries: list[tuple[str, str]], max_word_length: int) -> None:
        words = [norm for norm, _ in entries]
        lengths = [len(word) for word in words]
        self.display = {
            rank: display for rank, (norm, display) in enumerate(entries) if norm != display
        }

        ascii_words = all(word.isascii() for word in words)
        self.letters = array("B" if ascii_words else "I", [0])
        self.cuts = array(_unsigned_array_type(len(words)), [0])
        child_starts = array("I")
        # Each edge has a searchable first letter and an optional UTF-8 tail.
        # The root has no incoming edge.
        tail_starts = array("I", [0, 0])
        self.tails = bytearray()
        # Bit zero is the end-of-word symbol. Higher bits record suffix lengths.
        self.length_masks = array(_unsigned_array_type(1 << min(max_word_length, 31)))
        self.long_masks: dict[int, int] = {}
        mask_bits = self.length_masks.itemsize * 8

        # Each breadth-first row partitions its sorted span into consecutive child spans.
        # A terminal contributes one unit of mass before any letter branches.
        spans = [(0, len(words), 0)]
        while spans:
            next_spans: list[tuple[int, int, int]] = []
            for low, high, depth in spans:
                child_starts.append(len(self.letters))
                position = low
                mask = 0
                if position < high and lengths[position] == depth:
                    mask = 1
                    position += 1
                while position < high:
                    first = position
                    word = words[first]
                    letter = word[depth]
                    while position < high and words[position][depth] == letter:
                        mask |= 1 << (lengths[position] - depth)
                        position += 1
                    self.letters.append(ord(letter))
                    self.cuts.append(position - low)
                    # In a sorted span the first and last words delimit the common
                    # prefix. Stop at the first possible terminal or interval split.
                    end = depth + 1
                    if position == first + 1:
                        end = lengths[first]
                    else:
                        last = words[position - 1]
                        limit = min(lengths[first], lengths[position - 1])
                        while end < limit and word[end] == last[end]:
                            end += 1
                    if end > depth + 1:
                        self.tails.extend(word[depth + 1 : end].encode("utf-8"))
                    tail_starts.append(len(self.tails))
                    next_spans.append((first, position, end))
                if mask.bit_length() > mask_bits:
                    # Every nonempty span has a length bit, so zero can mark a side entry.
                    self.long_masks[len(self.length_masks)] = mask
                    mask = 0
                self.length_masks.append(mask)
            spans = next_spans

        child_starts.append(len(self.letters))
        self.child_starts = _compact_offsets(child_starts)
        self.tail_starts = _compact_offsets(tail_starts)

    @property
    def array_bytes(self) -> int:
        return len(self.tails) + sum(
            len(values) * values.itemsize
            for values in (
                self.letters,
                self.cuts,
                self.child_starts,
                self.length_masks,
                self.tail_starts,
            )
        )


class _PackedIntervalNode:
    """A search cursor with the half-open lexical rank interval [low, high)."""

    __slots__ = ("index", "position", "prefix", "low", "high", "lengths_mask", "tail")

    def __init__(
        self,
        index: _PackedIntervalIndex,
        position: int,
        prefix: str,
        low: int,
        high: int,
        tail: str = "",
    ) -> None:
        self.index = index
        self.position = position
        self.prefix = prefix
        self.tail = tail
        self.low = low
        self.high = high
        self.lengths_mask = index.length_masks[position] or index.long_masks.get(position, 0)

    @property
    def max_word_id(self) -> int:
        return self.high - 1

    @property
    def min_rem_len(self) -> int:
        return (self.lengths_mask & -self.lengths_mask).bit_length() - 1

    @property
    def word_id(self) -> int | None:
        return self.low if self.lengths_mask & 1 else None

    @property
    def word(self) -> str:
        return self.index.display.get(self.low, self.prefix)

    def candidates(
        self, required_ch: str | None, counts: dict[str, int], wildcards: int, min_id: int
    ) -> Iterator[tuple[str, _PackedIntervalNode]]:
        index = self.index
        first = index.child_starts[self.position]
        start = first
        stop = index.child_starts[self.position + 1]
        if required_ch is not None:
            codepoint = ord(required_ch)
            start = bisect_left(index.letters, codepoint, first, stop)
            if start == stop or index.letters[start] != codepoint:
                return
            stop = start + 1
        elif min_id > self.low:
            start = bisect_right(index.cuts, min_id - self.low, first, stop)

        for position in range(start, stop):
            ch = chr(index.letters[position])
            if not wildcards and not counts.get(ch):
                continue
            # Only read cuts for available letters. The first branch follows
            # the optional terminal unit, even when earlier branches are skipped.
            low = self.low + (
                index.cuts[position - 1] if position > first else self.lengths_mask & 1
            )
            high = self.low + index.cuts[position]
            begin = index.tail_starts[position]
            end = index.tail_starts[position + 1]
            tail = index.tails[begin:end].decode("utf-8") if end > begin else ""
            yield ch, _PackedIntervalNode(
                index, position, self.prefix + ch + tail, low, high, tail
            )


# Keep internal aliases for callers or tests inspecting 1.0.2 internals.
_ArithmeticIndex = _PackedIntervalIndex
_ArithmeticNode = _PackedIntervalNode


class _SearchNode(Protocol):
    tail: str

    @property
    def lengths_mask(self) -> int: ...

    @property
    def min_rem_len(self) -> int: ...

    @property
    def max_word_id(self) -> int: ...

    @property
    def word_id(self) -> int | None: ...

    @property
    def word(self) -> str | None: ...

    def candidates(
        self, required_ch: str | None, counts: dict[str, int], wildcards: int, min_id: int, /
    ) -> Iterable[tuple[str, _SearchNode]]: ...


class _AnagramSearch:
    """Shared recursive tree search for TrieBaseline and PackedIntervalTree."""

    fold_accents: bool
    word_count: int
    root: _SearchNode

    def find_anagrams(
        self,
        phrase: str,
        *,
        word_lengths: str | Sequence[int] | None = None,
        pattern: str | None = None,
        checking_letters: str | None = None,
        required_letters: str | None = None,
        min_word_length: int = 1,
        max_words: int | None = None,
        unique_word_sets: bool = True,
        time_limit: float | None = DEFAULT_TIME_LIMIT_SECONDS,
        max_results: int | None = None,
        cancel_event: threading.Event | None = None,
        on_result: Callable[[str], None] | None = None,
    ) -> AnagramResult:
        start_time = time.perf_counter()
        prepared = _prepare_query(
            phrase,
            word_count=self.word_count,
            fold_accents=self.fold_accents,
            word_lengths=word_lengths,
            pattern=pattern,
            checking_letters=checking_letters,
            required_letters=required_letters,
            min_word_length=min_word_length,
            max_words=max_words,
        )
        if prepared is None:
            return AnagramResult(anagrams=[], elapsed_seconds=time.perf_counter() - start_time)

        counts = prepared.counts
        wildcards = prepared.wildcards
        total_letters = prepared.total_letters
        resolved_lengths = prepared.resolved_lengths
        slots = prepared.slots

        deadline = (
            start_time + time_limit
            if time_limit is not None and time_limit > 0
            else None
        )

        results: list[str] = []
        seen_word_sets: set[tuple[int, ...]] | None = (
            set()
            if unique_word_sets and (resolved_lengths is not None or slots is not None)
            else None
        )
        enforce_monotonic_id = (
            unique_word_sets and resolved_lengths is None and slots is None
        )

        chosen_words: list[str] = []
        chosen_ids: list[int] = []
        nodes_visited = 0
        timed_out = False
        cancelled = False
        truncated = False
        stop_search = False

        root = self.root

        def should_stop() -> bool:
            nonlocal cancelled, timed_out, stop_search
            if cancel_event is not None and cancel_event.is_set():
                cancelled = stop_search = True
            elif deadline is not None and time.perf_counter() >= deadline:
                timed_out = stop_search = True
            return stop_search

        def emit_solution() -> None:
            nonlocal truncated, stop_search
            text = " ".join(chosen_words)
            results.append(text)
            if on_result is not None:
                on_result(text)
                should_stop()
            if max_results is not None and len(results) >= max_results:
                truncated = True
                stop_search = True

        def consume_tail(tail: str, start: int, budget: dict[str, int], blanks: int) -> int:
            for pos, letter in enumerate(tail, start):
                if slots is not None and slots[pos] not in (None, letter):
                    return -1
                if budget.get(letter, 0):
                    budget[letter] -= 1
                elif blanks:
                    blanks -= 1
                else:
                    return -1
            return blanks

        def search(
            node: _SearchNode,
            depth: int,
            word_idx: int,
            rem_total: int,
            rem_wildcards: int,
            min_allowed_id: int,
            counts: dict[str, int],
        ) -> None:
            nonlocal nodes_visited
            if stop_search:
                return

            if (nodes_visited & 511) == 0 and should_stop():
                return
            nodes_visited += 1

            if resolved_lengths is not None:
                target_len: int | None = resolved_lengths[word_idx]
            elif max_words is not None and word_idx == max_words - 1:
                # Final allowed word must consume all remaining letters.
                target_len = depth + rem_total
            else:
                target_len = None

            offset = total_letters - rem_total
            required_ch = slots[offset] if slots is not None else None

            candidates = node.candidates(required_ch, counts, rem_wildcards, min_allowed_id)

            for ch, child in candidates:
                if stop_search:
                    return

                avail = counts.get(ch, 0)
                if not avail and not rem_wildcards:
                    continue

                if enforce_monotonic_id and child.max_word_id < min_allowed_id:
                    continue

                tail = child.tail
                step = 1 + len(tail)
                next_depth = depth + step
                rem_after = rem_total - step
                if rem_after < 0:
                    continue
                if target_len is not None:
                    rem_needed = target_len - next_depth
                    if rem_needed < 0 or not ((child.lengths_mask >> rem_needed) & 1):
                        continue
                else:
                    if child.min_rem_len > rem_after:
                        continue
                    if min_word_length > 1 and next_depth < min_word_length:
                        needed_min = min_word_length - next_depth
                        if needed_min > rem_after or (child.lengths_mask >> needed_min) == 0:
                            continue

                # Only long edges need a private budget. A failed tail (including
                # repeated letters) must leave every sibling's counts intact.
                remaining = counts.copy() if tail else counts
                next_wildcards = rem_wildcards
                if avail:
                    remaining[ch] = avail - 1
                else:
                    next_wildcards -= 1
                if tail:
                    next_wildcards = consume_tail(tail, offset + 1, remaining, next_wildcards)
                    if next_wildcards < 0:
                        continue

                word_id = child.word_id
                if word_id is not None:
                    if target_len is not None:
                        can_finish_word = next_depth == target_len
                    else:
                        can_finish_word = next_depth >= min_word_length and (
                            rem_after == 0 or rem_after >= min_word_length
                        )

                    if can_finish_word and (
                        not enforce_monotonic_id or word_id >= min_allowed_id
                    ):
                        assert child.word is not None
                        chosen_words.append(child.word)
                        chosen_ids.append(word_id)

                        if rem_after == 0:
                            if resolved_lengths is None or len(chosen_words) == len(resolved_lengths):
                                if seen_word_sets is not None:
                                    key = tuple(sorted(chosen_ids))
                                    if key not in seen_word_sets:
                                        seen_word_sets.add(key)
                                        emit_solution()
                                else:
                                    emit_solution()
                        else:
                            if max_words is None or len(chosen_words) < max_words:
                                next_min_id = word_id if enforce_monotonic_id else 0
                                search(
                                    root,
                                    0,
                                    word_idx + 1,
                                    rem_after,
                                    next_wildcards,
                                    next_min_id,
                                    remaining,
                                )

                        chosen_ids.pop()
                        chosen_words.pop()

                if not stop_search and rem_after > 0 and child.lengths_mask > 1 and (
                    target_len is None or next_depth < target_len
                ):
                    search(
                        child,
                        next_depth,
                        word_idx,
                        rem_after,
                        next_wildcards,
                        min_allowed_id,
                        remaining,
                    )

                if avail and not tail:
                    counts[ch] = avail

        search(root, 0, 0, total_letters, wildcards, 0, dict(counts))

        return AnagramResult(
            anagrams=results,
            timed_out=timed_out,
            cancelled=cancelled,
            truncated=truncated,
            elapsed_seconds=time.perf_counter() - start_time,
            nodes_visited=nodes_visited,
        )


class PackedIntervalTree(_AnagramSearch):
    """Search packed uniform-mass lexical rank intervals (PyAna 1.0.2 benchmark architecture)."""

    def __init__(self, words: Iterable[str] = (), *, fold_accents: bool = False) -> None:
        self.fold_accents = fold_accents
        entries = _dictionary_entries(words, fold_accents=self.fold_accents)
        self.word_count = len(entries)
        self.max_word_length = max((len(norm) for norm, _ in entries), default=0)
        self._index = _PackedIntervalIndex(entries, self.max_word_length)
        self.root = _PackedIntervalNode(self._index, 0, "", 0, self.word_count)

    @property
    def index_array_bytes(self) -> int:
        """Payload in the six packed arrays, excluding display overrides and Python overhead."""
        return self._index.array_bytes


def solve_anagrams(
    phrase: str,
    words: Iterable[str],
    *,
    fold_accents: bool = False,
    backend: Literal["arithmetic", "packed_intervals"] = "arithmetic",
    **kwargs: object,
) -> AnagramResult:
    if backend == "arithmetic":
        tree: WordTree | PackedIntervalTree = WordTree(words, fold_accents=fold_accents)
    elif backend == "packed_intervals":
        tree = PackedIntervalTree(words, fold_accents=fold_accents)
    else:
        raise ValueError(
            f"Unsupported solver backend {backend!r}. Choose 'arithmetic' or 'packed_intervals'."
        )
    return tree.find_anagrams(phrase, **kwargs)  # type: ignore[arg-type]
