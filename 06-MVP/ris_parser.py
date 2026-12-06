"""RIS parsing utilities for the MVP skeleton.

This module deliberately uses only the Python standard library and does not
perform any network access. Uploaded RIS content is treated as data.
"""

import codecs
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


class RisDecodeError(ValueError):
    """Raised when an uploaded RIS file cannot be decoded safely."""


# Common RIS tags. Restricting tag detection to known tags prevents a wrapped
# abstract line such as "AI - ..." from being mistaken for a new field.
KNOWN_TAGS = {
    "TY", "ER",
    "A1", "A2", "A3", "A4", "AB", "AD", "AN", "AU", "AV",
    "BT", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8",
    "CA", "CN", "CP", "CT", "CY", "DA", "DB", "DO", "DP",
    "ED", "EP", "ET", "FN", "ID", "IS", "J1", "J2", "JA",
    "JF", "JO", "KW", "L1", "L2", "L3", "L4", "LA", "LB",
    "LK", "M1", "M2", "M3", "N1", "N2", "NV", "OP", "PB",
    "PP", "PY", "RI", "RN", "RP", "SE", "SN", "SP", "ST",
    "T1", "T2", "T3", "TA", "TI", "TT", "U1", "U2", "UR",
    "VL", "VO", "Y1",
}

STORED_FIELDS = {"TI", "T1", "AU", "A1", "PY", "Y1",
                 "JO", "JF", "T2", "AB", "KW", "DO"}

TAG_RE = re.compile(r"^([A-Z0-9]{2})\s{1,2}-\s?(.*)$")
YEAR_RE = re.compile(r"(19|20)\d{2}")
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", re.I)


@dataclass
class RisRecord:
    title: str = ""
    authors: List[str] = field(default_factory=list)
    year: str = ""
    journal: str = ""
    abstract: str = ""
    keywords: List[str] = field(default_factory=list)
    doi: str = ""

    @property
    def missing_abstract(self) -> bool:
        return not self.abstract.strip()


@dataclass
class RisParseResult:
    encoding: str
    records: List[RisRecord]
    warnings: List[str] = field(default_factory=list)


def decode_ris_bytes(raw: bytes) -> Tuple[str, str]:
    """Decode RIS bytes with UTF-8 first, then GB18030/GBK.

    A failure is explicit: callers must not silently replace malformed bytes.
    """
    if not raw or not raw.strip():
        raise RisDecodeError("文件为空，未找到可解析的 RIS 内容。")

    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        raise RisDecodeError("暂不支持 UTF-16 编码；请导出为 UTF-8 或 GBK/GB18030。")
    if b"\x00" in raw:
        raise RisDecodeError("文件包含二进制空字节，不是可识别的文本 RIS 文件。")

    try:
        return raw.decode("utf-8-sig"), "UTF-8"
    except UnicodeDecodeError:
        pass

    try:
        return raw.decode("gb18030"), "GB18030/GBK"
    except UnicodeDecodeError:
        raise RisDecodeError(
            "无法识别文件编码。请将 RIS 转为 UTF-8 或 GBK/GB18030 后重试。"
        )


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _unique(values: List[str]) -> List[str]:
    seen = set()
    result = []
    for value in values:
        value = _clean(value)
        if not value:
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _first(values: Dict[str, List[str]], tags: Tuple[str, ...]) -> str:
    for tag in tags:
        for value in values.get(tag, []):
            cleaned = _clean(value)
            if cleaned:
                return cleaned
    return ""


def _all(values: Dict[str, List[str]], tags: Tuple[str, ...]) -> List[str]:
    result = []
    for tag in tags:
        result.extend(values.get(tag, []))
    return _unique(result)


def _normalize_year(value: str) -> str:
    value = _clean(value)
    match = YEAR_RE.search(value)
    return match.group(0) if match else value


def _normalize_doi(value: str) -> str:
    value = _clean(value)
    value = DOI_PREFIX_RE.sub("", value)
    return value.strip().rstrip(".").lower()


def _split_keywords(values: List[str]) -> List[str]:
    items = []
    for value in values:
        for part in re.split(r"[;；]", value):
            cleaned = _clean(part)
            if cleaned:
                items.append(cleaned)
    return _unique(items)


def _finalize(values: Dict[str, List[str]]) -> RisRecord:
    title = _first(values, ("TI", "T1"))
    authors = _all(values, ("AU", "A1"))
    year = _normalize_year(_first(values, ("PY", "Y1")))
    journal = _first(values, ("JO", "JF", "T2"))
    abstract = _clean(" ".join(values.get("AB", [])))
    keywords = _split_keywords(values.get("KW", []))
    doi = _normalize_doi(_first(values, ("DO",)))
    return RisRecord(
        title=title,
        authors=authors,
        year=year,
        journal=journal,
        abstract=abstract,
        keywords=keywords,
        doi=doi,
    )


def parse_ris_bytes(raw: bytes) -> RisParseResult:
    text, encoding = decode_ris_bytes(raw)
    return parse_ris_text(text, encoding)


def parse_ris_text(text: str, encoding: str = "UTF-8") -> RisParseResult:
    """Parse one or more RIS records from text.

    The parser is tolerant of missing ER markers (the file end closes the last
    record) and reports that condition as a warning. It never invents fields.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("﻿"):
        text = text[1:]

    records: List[RisRecord] = []
    warnings: List[str] = []
    values: Dict[str, List[str]] = {}
    last_tag = None
    saw_er = False
    missing_er_count = 0

    def reset():
        nonlocal values, last_tag
        values = {}
        last_tag = None

    def finalize(at_end=False):
        nonlocal missing_er_count
        if not values:
            reset()
            return
        # A record with only TY and no mapped fields carries no useful data.
        if not any(tag in STORED_FIELDS for tag in values):
            reset()
            return
        if at_end and not saw_er:
            missing_er_count += 1
        records.append(_finalize(values))
        reset()

    for raw_line in text.split("\n"):
        line = raw_line.rstrip()
        if not line.strip():
            # Blank lines are separators/noise; they do not alter fields.
            continue

        match = TAG_RE.match(line)
        tag = match.group(1) if match else None

        if tag in KNOWN_TAGS:
            last_tag = tag
            if tag == "ER":
                saw_er = True
                finalize()
                saw_er = False
            elif tag == "TY":
                # Tolerate a prior record that lacked ER when a new TY starts.
                if values and any(t in STORED_FIELDS for t in values):
                    finalize()
                reset()
            else:
                value = match.group(2) if match else ""
                if tag in STORED_FIELDS:
                    values.setdefault(tag, []).append(value)
            continue

        # A continuation line belongs to the most recent stored field.
        if last_tag in STORED_FIELDS and line.strip():
            values.setdefault(last_tag, []).append(line.strip())

    if values:
        finalize(at_end=True)

    if not records:
        raise RisDecodeError("未找到有效 RIS 记录；请检查文件是否包含 TY/ER 标签。")
    if missing_er_count:
        warnings.append(
            "有 %d 条记录缺少 ER 结束标记，已按文件/下一条记录边界结束。"
            % missing_er_count
        )
    return RisParseResult(encoding=encoding, records=records, warnings=warnings)


def normalize_doi(doi: str) -> str:
    """Return the canonical DOI value stored in the local database."""
    return _normalize_doi(doi)


def title_year_key(title: str, year: str) -> str:
    """Build the normalized title + year key used for fallback deduplication."""
    normalized_title = unicodedata.normalize("NFKC", title or "").casefold()
    normalized_title = "".join(
        char for char in normalized_title if char.isalnum()
    )
    return "title_year:%s|%s" % (normalized_title, _normalize_year(year))


def dedupe_key(title: str, year: str, doi: str) -> str:
    """Build a stable key: DOI first, otherwise normalized title + year."""
    normalized_doi = _normalize_doi(doi)
    if normalized_doi:
        return "doi:" + normalized_doi
    return title_year_key(title, year)
