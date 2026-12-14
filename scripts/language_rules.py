#!/usr/bin/env python3
"""Shared language-rule loading, detection, tokenization, and text helpers."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

LANGUAGES_DIR = Path(__file__).resolve().parent.parent / "languages"

DEFAULT_PUNCTUATION: dict[str, str] = {
    "terminal": ".,!?…;:",
    "sentence_end": ".!?…",
    "quotes": "\"„“”«»",
    "dashes": "—–",
    "comma": ", ",
}

DEFAULTS: dict[str, Any] = {
    "language": "",
    "name": "",
    "direction": "ltr",
    "uppercase": True,
    "tokenization": "whitespace",
    "word_separator": " ",
    "line_unit": "word",
    "max_units_per_line": 2,
    "font_name": "Roboto",
    "punctuation": dict(DEFAULT_PUNCTUATION),
    "bad_end": [],
    "bad_start": [],
    "abbrev": [],
    "merge_pairs": [],
    "detect_tokens": [],
    "detect_chars": [],
    "scripts": [],
}

SCRIPT_RANGES: dict[str, list[tuple[int, int]]] = {
    "latin": [(0x0041, 0x005A), (0x0061, 0x007A), (0x00C0, 0x024F)],
    "cyrillic": [(0x0400, 0x04FF)],
    "arabic": [
        (0x0600, 0x06FF),
        (0x0750, 0x077F),
        (0x08A0, 0x08FF),
        (0xFB50, 0xFDFF),
        (0xFE70, 0xFEFF),
    ],
    "devanagari": [(0x0900, 0x097F)],
    "han": [(0x3400, 0x4DBF), (0x4E00, 0x9FFF)],
    "hiragana": [(0x3040, 0x309F)],
    "katakana": [(0x30A0, 0x30FF)],
    "hangul": [(0x1100, 0x11FF), (0x3130, 0x318F), (0xAC00, 0xD7AF)],
    "thai": [(0x0E00, 0x0E7F)],
}


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"Config not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{path} must contain a JSON object")
    return data


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value]
    return []


def validate_rules(data: dict[str, Any], source: str) -> None:
    for key in (
        "bad_end",
        "bad_start",
        "abbrev",
        "merge_pairs",
        "detect_tokens",
        "detect_chars",
        "scripts",
    ):
        if key in data and not isinstance(data[key], list):
            raise SystemExit(f"{source}: field {key!r} must be a list")
    for raw in data.get("merge_pairs", []):
        if not isinstance(raw, (list, tuple)) or len(raw) != 3:
            raise SystemExit(
                f"{source}: merge_pairs entries must be [LEFT, RIGHT, FUSED]"
            )
    direction = str(data.get("direction", "ltr")).lower()
    if direction not in {"ltr", "rtl"}:
        raise SystemExit(f"{source}: direction must be 'ltr' or 'rtl'")
    tokenization = str(data.get("tokenization", "whitespace")).lower()
    if tokenization not in {"whitespace", "characters"}:
        raise SystemExit(
            f"{source}: tokenization must be 'whitespace' or 'characters'"
        )
    line_unit = str(data.get("line_unit", "word")).lower()
    if line_unit not in {"word", "char"}:
        raise SystemExit(f"{source}: line_unit must be 'word' or 'char'")
    if "uppercase" in data and not isinstance(data["uppercase"], bool):
        raise SystemExit(f"{source}: uppercase must be true or false")
    if "max_units_per_line" in data and (
        not isinstance(data["max_units_per_line"], int)
        or data["max_units_per_line"] < 1
    ):
        raise SystemExit(f"{source}: max_units_per_line must be a positive int")
    if "punctuation" in data and not isinstance(data["punctuation"], dict):
        raise SystemExit(f"{source}: punctuation must be an object")


def normalize_language(code: str) -> str:
    return str(code).strip().lower().replace("_", "-").split("-")[0]


LIST_FIELDS = {
    "bad_end",
    "bad_start",
    "abbrev",
    "merge_pairs",
    "detect_tokens",
    "detect_chars",
    "scripts",
}


def merge_rules(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = json.loads(json.dumps(base))
    for key, value in override.items():
        if key == "punctuation" and isinstance(value, dict):
            result.setdefault("punctuation", {})
            for pkey, pvalue in value.items():
                if pkey in DEFAULT_PUNCTUATION:
                    result["punctuation"][pkey] = pvalue
        elif key in LIST_FIELDS and isinstance(value, list):
            result[key] = list(result.get(key, [])) + value
        else:
            result[key] = value
    return result


def load_language_rules(code: str) -> tuple[str, dict[str, Any]] | None:
    normalized = normalize_language(code)
    path = LANGUAGES_DIR / f"{normalized}.json"
    if not path.exists():
        return None
    data = load_json(path)
    validate_rules(data, str(path))
    rules = merge_rules(DEFAULTS, data)
    rules["language"] = normalized
    return normalized, rules


def language_from_whisper_json(srt_path: Path) -> tuple[str, str] | None:
    candidate = srt_path.with_suffix(".json")
    if not candidate.exists():
        return None
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    language = data.get("language")
    if isinstance(language, str) and language.strip():
        return normalize_language(language), str(candidate)
    return None


def language_from_lang_file(srt_path: Path) -> tuple[str, str] | None:
    candidate = srt_path.with_suffix(".lang")
    if not candidate.exists():
        return None
    language = candidate.read_text(encoding="utf-8").strip()
    if language:
        return normalize_language(language), str(candidate)
    return None


def read_srt_text(path: Path) -> str:
    if not path.exists():
        return ""
    raw = path.read_text(encoding="utf-8-sig")
    lines = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        block_lines = [line for line in block.splitlines() if line.strip()]
        timing_index = next(
            (i for i, line in enumerate(block_lines) if "-->" in line), None
        )
        if timing_index is None:
            continue
        lines.extend(block_lines[timing_index + 1 :])
    return " ".join(lines)


def _language_score(text: str, rules: dict[str, Any]) -> tuple[int, float]:
    vocab = {
        str(word).lower()
        for key in ("bad_end", "bad_start", "detect_tokens")
        for word in rules.get(key, [])
        if str(word).strip()
    }
    if not vocab:
        return 0, 0.0
    char_score = sum(
        text.count(str(char)) for char in rules.get("detect_chars", [])
    )
    if rules.get("tokenization") == "characters":
        score = sum(text.count(token) for token in vocab) + char_score
        return score, score / max(len(text), 1)
    tokens = re.findall(
        r"[^\W\d_]+(?:['’\-][^\W\d_]+)*", text.lower(), flags=re.UNICODE
    )
    if not tokens:
        return char_score, 0.0
    score = sum(1 for token in tokens if token in vocab) + char_score
    return score, score / len(tokens)


def script_counts(text: str) -> dict[str, int]:
    counts = {name: 0 for name in SCRIPT_RANGES}
    for char in text:
        codepoint = ord(char)
        for name, ranges in SCRIPT_RANGES.items():
            if any(low <= codepoint <= high for low, high in ranges):
                counts[name] += 1
                break
    return counts


def detect_language_from_text(text: str) -> str | None:
    if len(text.strip()) < 3 or not LANGUAGES_DIR.exists():
        return None
    counts = script_counts(text)
    total_letters = sum(counts.values())
    if total_letters < 3:
        return None

    configs = []
    for path in sorted(LANGUAGES_DIR.glob("*.json")):
        data = load_json(path)
        validate_rules(data, str(path))
        rules = merge_rules(DEFAULTS, data)
        scripts = rules.get("scripts") or []
        script_score = sum(counts.get(name, 0) for name in scripts)
        score, ratio = _language_score(text, rules)
        minimum_ratio = 0.02 if rules.get("tokenization") == "characters" else 0.05
        configs.append(
            {
                "code": path.stem,
                "rules": rules,
                "script_score": script_score,
                "score": score,
                "ratio": ratio,
                "minimum_ratio": minimum_ratio,
            }
        )

    scripted = [item for item in configs if item["script_score"] > 0]
    if scripted:
        configs = scripted
        if len(configs) == 1:
            return configs[0]["code"]

    passed = [
        item
        for item in configs
        if item["score"] >= 3 and item["ratio"] >= item["minimum_ratio"]
    ]
    if passed:
        passed.sort(
            key=lambda item: (item["script_score"], item["score"], item["ratio"]),
            reverse=True,
        )
        if len(passed) > 1:
            first, second = passed[0], passed[1]
            if (first["script_score"], first["score"]) == (
                second["script_score"],
                second["score"],
            ):
                return None
        return passed[0]["code"]

    if configs:
        configs.sort(key=lambda item: item["script_score"], reverse=True)
        if len(configs) == 1 or (
            configs[0]["script_score"] > configs[1]["script_score"]
        ):
            return configs[0]["code"]
    return None


def resolve_language(
    srt_path: Path,
    text: str | None = None,
    language: str | None = None,
) -> tuple[str | None, dict[str, Any], str]:
    """Return (code, merged rules, source)."""
    if language:
        loaded = load_language_rules(language)
        if loaded is None:
            raise SystemExit(
                f"No language rules for {language!r}; expected "
                f"{LANGUAGES_DIR}/<code>.json"
            )
        code, rules = loaded
        return code, rules, "--language"

    detected = language_from_whisper_json(srt_path)
    if detected is None:
        detected = language_from_lang_file(srt_path)
    if detected is not None:
        code, origin = detected
        loaded = load_language_rules(code)
        if loaded is not None:
            normalized, rules = loaded
            return normalized, rules, origin

    sample = text if text is not None else read_srt_text(srt_path)
    code = detect_language_from_text(sample)
    if code is not None:
        loaded = load_language_rules(code)
        if loaded is not None:
            normalized, rules = loaded
            return normalized, rules, "text match"

    return None, merge_rules(DEFAULTS, {}), "neutral"


def write_lang_sidecar(srt_path: Path, code: str | None) -> Path | None:
    if not code:
        return None
    sidecar = srt_path.with_suffix(".lang")
    sidecar.write_text(code + "\n", encoding="utf-8")
    return sidecar


def text_transform(text: str, rules: dict[str, Any]) -> str:
    return text.upper() if rules.get("uppercase", True) else text


def join_tokens(tokens: list[str], rules: dict[str, Any]) -> str:
    return str(rules.get("word_separator", " ")).join(tokens)


def split_graphemes(text: str) -> list[str]:
    clusters: list[str] = []
    for char in text:
        if char.isspace():
            continue
        attach = bool(clusters) and (
            unicodedata.category(char) in {"Mn", "Mc", "Me"}
            or char in {"\u200d", "\ufe0f"}
            or clusters[-1].endswith("\u200d")
        )
        if attach:
            clusters[-1] += char
        else:
            clusters.append(char)
    return clusters


def tokenize(text: str, rules: dict[str, Any]) -> list[str]:
    if rules.get("tokenization") == "characters":
        clusters = split_graphemes(text)
        punctuation = set(
            punctuation_chars(rules, "terminal")
            + punctuation_chars(rules, "sentence_end")
            + punctuation_chars(rules, "quotes")
        )
        tokens: list[str] = []
        for cluster in clusters:
            if (
                tokens
                and punctuation
                and all(char in punctuation for char in cluster)
            ):
                tokens[-1] += cluster
            else:
                tokens.append(cluster)
        return tokens
    return text.split()


def punctuation_chars(rules: dict[str, Any], key: str) -> str:
    value = (rules.get("punctuation") or {}).get(key, DEFAULT_PUNCTUATION.get(key, ""))
    if isinstance(value, (list, tuple, set)):
        return "".join(str(item) for item in value)
    return str(value)


def sentence_end(text: str, rules: dict[str, Any]) -> bool:
    if not text:
        return False
    abbrev = {str(token) for token in rules.get("abbrev", [])}
    if text in abbrev:
        return False
    chars = punctuation_chars(rules, "sentence_end")
    return bool(chars) and text[-1] in chars
