"""Zero-hardcoded-name column type detection and deterministic text normalization."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re
from typing import Any

import pandas as pd

INVISIBLE_CHARS_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
MULTI_WS_RE = re.compile(r"\s+")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_HINT_RE = re.compile(r"(\d{1,4}[-/]\d{1,2}[-/]\d{1,4})|(\d{1,2}:\d{2})|(\b\d{4}-\d{2}-\d{2}T)")
NUMERIC_ONLY_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)$")
LIKERT_PREFIX_RE = re.compile(r"^\s*([1-7])\s*(?:[-–—:.)\]]+\s*|\s+)(.+?)\s*$")
TOKEN_SEP_RE = re.compile(r"\s*[,;]\s*")

DEFAULT_MISSING_TOKENS = frozenset(
    {"", "-", "--", "---", "n/a", "na", "null", "nan", "nil", "#n/a", "?"}
)

# Known 5-point verbal Likert scales in English and Indonesian.
VERBAL_LIKERT_SCALES: list[dict[str, int]] = [
    {
        "strongly disagree": 1,
        "disagree": 2,
        "neutral": 3,
        "neither agree nor disagree": 3,
        "agree": 4,
        "strongly agree": 5,
    },
    {
        "very dissatisfied": 1,
        "dissatisfied": 2,
        "neutral": 3,
        "satisfied": 4,
        "very satisfied": 5,
    },
    {
        "never": 1,
        "rarely": 2,
        "sometimes": 3,
        "often": 4,
        "always": 5,
    },
    {
        "very poor": 1,
        "poor": 2,
        "fair": 3,
        "average": 3,
        "good": 4,
        "excellent": 5,
        "very good": 5,
    },
    {
        "sangat tidak setuju": 1,
        "tidak setuju": 2,
        "netral": 3,
        "ragu-ragu": 3,
        "cukup setuju": 3,
        "setuju": 4,
        "sangat setuju": 5,
    },
    {
        "sangat tidak puas": 1,
        "tidak puas": 2,
        "cukup puas": 3,
        "netral": 3,
        "puas": 4,
        "sangat puas": 5,
    },
    {
        "tidak pernah": 1,
        "jarang": 2,
        "kadang-kadang": 3,
        "sering": 4,
        "selalu": 5,
    },
]

# Short acronyms that should keep uppercase when choosing canonical display casing.
COMMON_ACRONYMS = frozenset(
    {
        "ai", "api", "bi", "cli", "css", "csv", "db", "erp", "etl", "faq",
        "gpu", "hr", "html", "id", "iot", "it", "js", "json", "kpi", "llm",
        "mba", "ml", "nlp", "os", "pdf", "phd", "qa", "r", "saas", "sd",
        "sdk", "seo", "sma", "smk", "smp", "sql", "stem", "ui", "uk", "url",
        "us", "usa", "ux", "vr", "xml",
    }
)


@dataclass
class ColumnProfile:
    name: str
    detected_type: str
    scale_min: int | None = None
    scale_max: int | None = None
    likert_labels: dict[str, str] = field(default_factory=dict)
    likert_mode: str | None = None
    delimiter: str | None = None


def clean_text_cell(value: Any, missing_tokens: frozenset[str] = DEFAULT_MISSING_TOKENS) -> Any:
    """Strip whitespace and invisible characters; convert placeholder tokens to None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if pd.isna(value):
        return None
    if isinstance(value, (pd.Timestamp,)):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value

    text = str(value).replace("\u00a0", " ")
    text = INVISIBLE_CHARS_RE.sub("", text)
    text = MULTI_WS_RE.sub(" ", text).strip()
    if text.lower() in missing_tokens:
        return None
    return text


def clean_header_names(raw_headers: list[Any]) -> tuple[list[str], list[dict[str, str]]]:
    """Normalize whitespace in column headers and disambiguate duplicate names."""
    seen: dict[str, int] = {}
    cleaned: list[str] = []
    changes: list[dict[str, str]] = []

    for idx, raw in enumerate(raw_headers):
        raw_str = "" if raw is None or (isinstance(raw, float) and pd.isna(raw)) else str(raw)
        norm = INVISIBLE_CHARS_RE.sub("", raw_str.replace("\u00a0", " "))
        norm = MULTI_WS_RE.sub(" ", norm).strip()
        if not norm:
            norm = f"Column {idx + 1}"

        base = norm
        if base in seen:
            seen[base] += 1
            norm = f"{base} ({seen[base]})"
        else:
            seen[base] = 1

        if norm != raw_str:
            changes.append({"raw": raw_str, "clean": norm})
        cleaned.append(norm)

    return cleaned, changes


def _damerau_distance(a: str, b: str) -> int:
    """Optimal String Alignment distance where adjacent character transpositions cost 1."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la

    dp = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        dp[i][0] = i
    for j in range(lb + 1):
        dp[0][j] = j

    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            best = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                best = min(best, dp[i - 2][j - 2] + 1)
            dp[i][j] = best
    return dp[la][lb]


def _digits_signature(text: str) -> str:
    return "".join(re.findall(r"\d+", text))


def _smart_title_case(text: str) -> str:
    """Convert all-lower or all-upper labels to readable casing while preserving acronyms."""
    tokens = text.split(" ")
    out: list[str] = []
    minor_words = {"and", "or", "of", "in", "on", "at", "to", "for", "the", "a", "an", "dan", "di", "ke", "dari", "yang"}
    for i, tok in enumerate(tokens):
        if "/" in tok:
            parts = [p.upper() if p.lower() in COMMON_ACRONYMS else p.capitalize() for p in tok.split("/")]
            out.append("/".join(parts))
            continue
        low = tok.lower()
        if low in COMMON_ACRONYMS:
            out.append(low.upper())
        elif i > 0 and low in minor_words:
            out.append(low)
        else:
            out.append(tok.capitalize())
    return " ".join(out)


def _choose_canonical_casing(variants: Counter[str]) -> str:
    """Pick the cleanest casing among case-insensitive equivalents."""
    scored: list[tuple[int, int, str]] = []
    for text, count in variants.items():
        if text.lower() in COMMON_ACRONYMS:
            return text.upper()
        is_mixed = (not text.islower()) and (not text.isupper())
        is_short_acronym = text.isupper() and len(text) <= 4 and text.isalpha()
        style_score = 2 if (is_mixed or is_short_acronym) else (1 if text.islower() else 0)
        scored.append((style_score, count, text))

    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    best_style, _, best_text = scored[0]
    if best_style == 2:
        return best_text
    return _smart_title_case(best_text)


def build_categorical_normalizer(
    values: list[str],
    fuzzy_threshold: float = 0.86,
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Build a deterministic raw-value -> canonical-value map for casing and typos."""
    if not values:
        return {}, []

    raw_counts = Counter(values)
    by_lower: dict[str, Counter[str]] = {}
    for val, cnt in raw_counts.items():
        by_lower.setdefault(val.lower(), Counter())[val] += cnt

    lower_canonical: dict[str, str] = {}
    lower_totals: Counter[str] = Counter()
    for low, variants in by_lower.items():
        lower_canonical[low] = _choose_canonical_casing(variants)
        lower_totals[low] = sum(variants.values())

    # Sort descending by frequency so dominant spellings absorb rare typos.
    ordered_lowers = [low for low, _ in sorted(lower_totals.items(), key=lambda x: (-x[1], x[0]))]
    typo_target: dict[str, str] = {}

    for idx, candidate in enumerate(ordered_lowers):
        cand_count = lower_totals[candidate]
        if len(candidate) < 5:
            continue
        cand_digits = _digits_signature(candidate)

        for major in ordered_lowers[:idx]:
            major_count = lower_totals[major]
            # Only collapse a clearly rarer variant into a more common spelling.
            if cand_count > max(2, int(major_count * 0.35)) or major_count <= cand_count:
                continue
            if cand_digits != _digits_signature(major):
                continue

            # Guard against merging labels differing only by a single code letter (e.g. Option A vs Option B).
            if len(candidate) == len(major) and candidate[:-1] == major[:-1] and candidate.endswith(" ") is False:
                if len(candidate) >= 2 and candidate[-2] == " ":
                    continue

            ratio = SequenceMatcher(None, candidate, major).ratio()
            dist = _damerau_distance(candidate, major)
            min_len = min(len(candidate), len(major))
            max_dist = 1 if min_len < 7 else 2
            if (dist == 1 and min_len >= 5) or (ratio >= fuzzy_threshold and dist <= max_dist):
                typo_target[candidate] = major
                break

    mapping: dict[str, str] = {}
    merges: list[dict[str, Any]] = []
    for raw_val, cnt in sorted(raw_counts.items()):
        low = raw_val.lower()
        target_low = typo_target.get(low, low)
        canonical = lower_canonical[target_low]
        mapping[raw_val] = canonical
        if canonical != raw_val:
            reason = "typo" if low in typo_target else "casing"
            merges.append({"from": raw_val, "to": canonical, "count": cnt, "reason": reason})

    return mapping, merges


def _parse_numeric_value(val: Any) -> float | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return None if pd.isna(val) else float(val)
    text = str(val).strip().replace(",", "")
    if NUMERIC_ONLY_RE.match(text):
        try:
            return float(text)
        except ValueError:
            return None
    return None


def _is_timestamp_series(non_null: pd.Series) -> bool:
    if len(non_null) == 0:
        return False
    if pd.api.types.is_datetime64_any_dtype(non_null):
        return True

    sample = non_null.tolist()
    if all(isinstance(v, pd.Timestamp) for v in sample):
        return True

    str_vals = [str(v).strip() for v in sample]
    # Pure numeric values should never be interpreted as Unix timestamps.
    if sum(1 for s in str_vals if NUMERIC_ONLY_RE.match(s)) / len(str_vals) > 0.5:
        return False

    date_hint_ratio = sum(1 for s in str_vals if DATE_HINT_RE.search(s)) / len(str_vals)
    if date_hint_ratio < 0.7:
        return False

    parsed = pd.to_datetime(pd.Series(str_vals), format="mixed", errors="coerce")
    return float(parsed.notna().mean()) >= 0.8


def _detect_likert(non_null: pd.Series) -> ColumnProfile | None:
    vals = non_null.tolist()
    n = len(vals)
    if n == 0:
        return None

    # Case 1: Pure numeric integer Likert (1..5 or 1..7).
    nums: list[int] = []
    for v in vals:
        parsed = _parse_numeric_value(v)
        if parsed is not None and float(parsed).is_integer():
            nums.append(int(parsed))

    if len(nums) / n >= 0.85 and nums:
        min_v, max_v = min(nums), max(nums)
        if min_v >= 1 and max_v <= 5:
            return ColumnProfile(
                name="",
                detected_type="likert_5",
                scale_min=1,
                scale_max=5,
                likert_mode="numeric",
            )
        if min_v >= 1 and max_v <= 7 and max_v > 5:
            return ColumnProfile(
                name="",
                detected_type="likert_7",
                scale_min=1,
                scale_max=7,
                likert_mode="numeric",
            )

    str_vals = [str(v).strip() for v in vals]

    # Case 2: Number-prefixed Likert such as "5 - Strongly Agree" or "1: Sangat Tidak Setuju".
    prefixed_nums: list[int] = []
    prefix_labels: dict[int, Counter[str]] = {}
    for s in str_vals:
        m = LIKERT_PREFIX_RE.match(s)
        if m:
            num = int(m.group(1))
            label = m.group(2).strip()
            prefixed_nums.append(num)
            prefix_labels.setdefault(num, Counter())[label] += 1
        else:
            parsed = _parse_numeric_value(s)
            if parsed is not None and float(parsed).is_integer() and 1 <= int(parsed) <= 7:
                prefixed_nums.append(int(parsed))

    if len(prefixed_nums) / n >= 0.85 and prefix_labels:
        max_v = max(prefixed_nums)
        scale_max = 5 if max_v <= 5 else 7
        canonical_labels = {
            str(k): _choose_canonical_casing(cnt) for k, cnt in sorted(prefix_labels.items())
        }
        return ColumnProfile(
            name="",
            detected_type=f"likert_{scale_max}",
            scale_min=1,
            scale_max=scale_max,
            likert_labels=canonical_labels,
            likert_mode="prefixed",
        )

    # Case 3: Verbal Likert scale matched against known 5-point lexicons (allowing minor typos).
    lower_vals = [s.lower() for s in str_vals]
    for lexicon in VERBAL_LIKERT_SCALES:
        keys = list(lexicon.keys())
        matched = 0
        found_labels: dict[int, Counter[str]] = {}
        for orig, low in zip(str_vals, lower_vals):
            score = lexicon.get(low)
            if score is None and len(low) >= 5:
                for key in keys:
                    if SequenceMatcher(None, low, key).ratio() >= 0.86 and _damerau_distance(low, key) <= 2:
                        score = lexicon[key]
                        break
            if score is not None:
                matched += 1
                found_labels.setdefault(score, Counter())[orig] += 1

        if matched / n >= 0.85:
            canonical_labels = {
                str(k): _choose_canonical_casing(cnt) for k, cnt in sorted(found_labels.items())
            }
            return ColumnProfile(
                name="",
                detected_type="likert_5",
                scale_min=1,
                scale_max=5,
                likert_labels=canonical_labels,
                likert_mode="verbal",
            )

    return None


def parse_likert_value(val: Any, profile: ColumnProfile) -> int | None:
    """Extract an integer Likert score from a cleaned cell using the detected profile."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None

    parsed = _parse_numeric_value(val)
    if parsed is not None and float(parsed).is_integer():
        ival = int(parsed)
        if (profile.scale_min or 1) <= ival <= (profile.scale_max or 5):
            return ival

    text = str(val).strip()
    m = LIKERT_PREFIX_RE.match(text)
    if m:
        ival = int(m.group(1))
        if (profile.scale_min or 1) <= ival <= (profile.scale_max or 5):
            return ival

    low = text.lower()
    for lexicon in VERBAL_LIKERT_SCALES:
        if low in lexicon:
            return lexicon[low]
        if len(low) >= 5:
            for key, score in lexicon.items():
                if SequenceMatcher(None, low, key).ratio() >= 0.86 and _damerau_distance(low, key) <= 2:
                    return score
    return None


def _detect_multi_choice(non_null: pd.Series) -> str | None:
    """Return delimiter (',' or ';') if series looks like Google Forms checkboxes."""
    str_vals = [str(v).strip() for v in non_null.tolist()]
    n = len(str_vals)
    if n < 3:
        return None

    for delim in (",", ";"):
        rows_with_delim = [s for s in str_vals if delim in s]
        if len(rows_with_delim) < 2 or (len(rows_with_delim) / n) < 0.15:
            continue

        all_tokens: list[str] = []
        multi_token_lengths: list[int] = []
        sentence_like = 0
        for s in str_vals:
            parts = [p.strip() for p in s.split(delim) if p.strip()]
            if len(parts) > 1:
                multi_token_lengths.append(len(parts))
            for p in parts:
                all_tokens.append(p.lower())
                if len(p) > 55 or p.endswith("."):
                    sentence_like += 1

        if not all_tokens or not multi_token_lengths:
            continue

        unique_tokens = len(set(all_tokens))
        avg_token_len = sum(len(t) for t in all_tokens) / len(all_tokens)
        repeat_ratio = len(all_tokens) / max(1, unique_tokens)

        if (
            unique_tokens <= 25
            and avg_token_len <= 38
            and (sentence_like / len(all_tokens)) < 0.15
            and repeat_ratio >= 1.6
        ):
            return delim

    return None


def detect_column_profile(name: str, series: pd.Series) -> ColumnProfile:
    """Auto-detect column semantic type strictly from cell values, never header names."""
    non_null = series.dropna()
    if len(non_null) == 0:
        return ColumnProfile(name=name, detected_type="free_text")

    if _is_timestamp_series(non_null):
        return ColumnProfile(name=name, detected_type="timestamp")

    str_vals = [str(v).strip() for v in non_null.tolist()]
    email_ratio = sum(1 for s in str_vals if EMAIL_RE.match(s)) / len(str_vals)
    if email_ratio >= 0.8:
        return ColumnProfile(name=name, detected_type="identifier")

    likert = _detect_likert(non_null)
    if likert is not None:
        likert.name = name
        return likert

    numeric_ratio = sum(1 for v in non_null.tolist() if _parse_numeric_value(v) is not None) / len(non_null)
    if numeric_ratio >= 0.85:
        return ColumnProfile(name=name, detected_type="numeric")

    multi_delim = _detect_multi_choice(non_null)
    if multi_delim is not None:
        return ColumnProfile(name=name, detected_type="multi_choice", delimiter=multi_delim)

    lower_unique = len({s.lower() for s in str_vals})
    avg_len = sum(len(s) for s in str_vals) / len(str_vals)
    max_len = max(len(s) for s in str_vals)
    unique_ratio = lower_unique / len(str_vals)

    if avg_len <= 60 and max_len <= 120 and (lower_unique <= 15 or (unique_ratio <= 0.45 and lower_unique <= 25)):
        return ColumnProfile(name=name, detected_type="single_choice")

    return ColumnProfile(name=name, detected_type="free_text")
