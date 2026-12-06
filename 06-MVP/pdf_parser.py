"""Deterministic PDF metadata extraction for the MVP.

The parser reads a small, fixed number of leading pages with pypdf and keeps
only bibliographic metadata plus the abstract. It never executes PDF content,
never calls the network, and never stores the full text. Missing fields are
reported as warnings; a structurally unreadable or encrypted PDF raises
``PdfParseError`` so the caller can fail that file alone.
"""

import io
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MAX_TEXT_PAGES = 3
MAX_ABSTRACT_CHARS = 2000
MAX_TITLE_CHARS = 300
MAX_AUTHOR_CHARS = 1000
MAX_JOURNAL_CHARS = 300
MAX_DOI_CHARS = 500
MAX_KEYWORDS = 20
MIN_ABSTRACT_CHARS = 20
YEAR_MIN = 1900

YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
TEXT_YEAR_RE = re.compile(r"(?<![\d.])(19\d{2}|20\d{2})(?!\d)")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>]+", re.IGNORECASE)
ABSTRACT_HEAD_RE = re.compile(
    r"(?im)^[ \t]*(?:abstract|摘\s*要)[ \t]*[:：]?[ \t]*"
)
ABSTRACT_END_RE = re.compile(
    r"(?im)^[ \t]*(?:"
    r"(?:key\s*words?|keywords)\b|关键词|关键字|"
    r"(?:\d{1,2}[.、]?\s*)?introduction|引\s*言"
    r")[ \t]*[:：]?"
)
KEYWORDS_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:key\s*words?|keywords|关键词|关键字)[ \t]*[:：]?[ \t]*(.*)$"
)
GENERIC_TITLE_RE = re.compile(
    r"^(?:untitled|无标题|未命名|microsoft\s+(?:word|powerpoint)\b.*|"
    r"document\s*\d*|slide\s*\d*|scan(?:ned)?\s*\d*|pdf\s*\d*)$",
    re.IGNORECASE,
)
TITLE_PENALTY_RE = re.compile(
    r"(?:doi|https?://|www\.|@|copyright|©|received|accepted|"
    r"published(?:\s+online)?|issn|volume\s+\d|issue\s+\d|"
    r"university|department|college|institute|laboratory|school of)",
    re.IGNORECASE,
)


class PdfParseError(ValueError):
    """Raised when one uploaded PDF cannot be parsed safely."""


@dataclass
class PdfRecord:
    title: str = ""
    authors: List[str] = field(default_factory=list)
    year: str = ""
    journal: str = ""
    abstract: str = ""
    doi: str = ""
    keywords: List[str] = field(default_factory=list)
    source_type: str = "PDF"
    source_filename: str = ""

    @property
    def missing_abstract(self) -> bool:
        return not self.abstract.strip()

    def as_candidate(self) -> Dict:
        """Return the dictionary shape expected by Database.add_papers."""
        return {
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "journal": self.journal,
            "abstract": self.abstract,
            "keywords": list(self.keywords),
            "doi": self.doi,
            "source_type": self.source_type,
            "source_filename": self.source_filename,
            "missing_abstract": self.missing_abstract,
        }


@dataclass
class PdfParseResult:
    record: PdfRecord
    warnings: List[str] = field(default_factory=list)
    page_count: int = 0
    text_pages: int = 0


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _clean_doi(value: str) -> str:
    value = (value or "").strip()
    value = re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "", value, flags=re.I
    )
    value = value.strip().strip("\"'<>")
    value = value.rstrip(".,;:)]}")
    return value[:MAX_DOI_CHARS].lower()


def _valid_year(year: int) -> bool:
    return YEAR_MIN <= year <= date.today().year + 1


def _metadata_map(reader) -> Dict[str, str]:
    try:
        metadata = reader.metadata
    except Exception:
        return {}
    if not metadata:
        return {}
    result: Dict[str, str] = {}
    try:
        items = metadata.items()
    except Exception:
        items = []
    for key, value in items:
        if value is None:
            continue
        name = str(key).lstrip("/").strip().casefold()
        text = _clean(str(value))
        if name and text:
            result[name] = text
    return result


def _first_metadata(metadata: Dict[str, str], names: Tuple[str, ...]) -> str:
    for name in names:
        value = metadata.get(name)
        if value:
            return value
    return ""


def _is_plausible_title(value: str) -> bool:
    value = _clean(value)
    if len(value) < 3 or len(value) > MAX_TITLE_CHARS:
        return False
    if not re.search(r"[0-9A-Za-z一-鿿]", value):
        return False
    if GENERIC_TITLE_RE.match(value):
        return False
    if not re.search(r"[A-Za-z一-鿿]", value):
        return False
    return True


def _title_from_text(page_text: str) -> str:
    """Pick the most title-like line from the first lines of page one."""
    if not page_text.strip():
        return ""
    abstract_match = ABSTRACT_HEAD_RE.search(page_text)
    head = page_text[: abstract_match.start()] if abstract_match else page_text
    lines = [_clean(line) for line in head.splitlines()]
    lines = [line for line in lines if line][:20]

    best_line = ""
    best_score = None
    for index, line in enumerate(lines):
        if len(line) < 8 or len(line) > MAX_TITLE_CHARS:
            continue
        lowered = line.casefold()
        if lowered.startswith(
            ("abstract", "摘要", "keywords", "key words", "关键词", "引言")
        ):
            continue
        if re.fullmatch(r"[\d\s\-–—/.,:;()]+", line):
            continue
        if TITLE_PENALTY_RE.search(line):
            continue
        words = line.split()
        cjk_chars = len(re.findall(r"[一-鿿]", line))
        score = min(len(line), 160) / 50.0
        score += min(len(words), 8) * 0.3
        score += min(cjk_chars, 40) / 15.0
        if line[0].isupper() or cjk_chars >= 6:
            score += 0.5
        if line.endswith((".", "。", ";", "；", ":")):
            score -= 0.5
        score -= index * 0.1
        if best_score is None or score > best_score:
            best_line = line
            best_score = score
    return best_line[:MAX_TITLE_CHARS]


def _split_authors(value: str) -> List[str]:
    authors: List[str] = []
    seen = set()
    for part in re.split(r"\s*(?:;|；|,|，|\band\b)\s*", value or "", flags=re.I):
        cleaned = _clean(part).strip(" .;；,，")
        if not cleaned or cleaned.casefold() in {"et al", "et al.", "and", "等"}:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        authors.append(cleaned[:200])
    return authors


def _year_from_metadata(metadata: Dict[str, str]) -> Tuple[str, Optional[str]]:
    raw = _first_metadata(metadata, ("creationdate", "moddate"))
    if not raw:
        return "", None
    # PDF date strings look like "D:202401010000Z"; the year is followed
    # immediately by month/day digits, so \b-based year regexes do not match.
    year_text = ""
    compact = re.search(r"\bD:\s*(\d{4})", raw, re.I)
    if compact:
        year_text = compact.group(1)
    else:
        match = YEAR_RE.search(raw)
        if match:
            year_text = match.group(0)
    if not year_text:
        return "", "PDF 元数据日期无法识别年份。"
    year = int(year_text)
    if not _valid_year(year):
        return "", "PDF 元数据日期中的年份不在合理范围内，已忽略。"
    return str(year), None


def _year_from_text(page_text: str) -> str:
    for match in TEXT_YEAR_RE.finditer(page_text or ""):
        year = int(match.group(0))
        if _valid_year(year):
            return str(year)
    return ""


def _extract_doi(metadata: Dict[str, str], texts: List[str]) -> str:
    candidates: List[str] = []
    for name in (
        "doi",
        "prism:doi",
        "dc:identifier",
        "identifier",
        "citation_doi",
    ):
        value = metadata.get(name, "")
        if value:
            candidates.append(value)
    candidates.extend(value for value in metadata.values())
    candidates.extend(texts)
    for candidate in candidates:
        match = DOI_RE.search(candidate)
        if not match:
            continue
        doi = _clean_doi(match.group(0))
        if doi:
            return doi
    return ""


def _extract_journal(metadata: Dict[str, str]) -> str:
    value = _first_metadata(
        metadata,
        (
            "journal",
            "publication",
            "publication title",
            "publicationtitle",
            "container-title",
            "prism:publicationname",
        ),
    )
    value = _clean(value)
    if not value or len(value) > MAX_JOURNAL_CHARS:
        return ""
    return value


def _extract_abstract(page_text: str) -> Tuple[str, bool]:
    """Return (abstract, truncated). Empty string means not found."""
    if not page_text.strip():
        return "", False
    match = ABSTRACT_HEAD_RE.search(page_text)
    if not match:
        return "", False
    start = match.end()
    end_match = ABSTRACT_END_RE.search(page_text, start)
    if end_match:
        segment = page_text[start:end_match.start()]
    else:
        paragraph = re.search(r"\n[ \t]*\n", page_text[start:])
        segment = (
            page_text[start:start + paragraph.start()]
            if paragraph
            else page_text[start:]
        )
    segment = _clean(segment)
    if len(segment) < MIN_ABSTRACT_CHARS:
        return "", False
    truncated = len(segment) > MAX_ABSTRACT_CHARS
    if truncated:
        segment = segment[:MAX_ABSTRACT_CHARS].rstrip()
    return segment, truncated


def _extract_keywords(page_text: str) -> List[str]:
    if not page_text.strip():
        return []
    match = KEYWORDS_LINE_RE.search(page_text)
    if not match:
        return []
    raw = match.group(1).strip()
    if not raw:
        # Keywords may be wrapped onto the following one or two lines.
        lines = page_text[match.end():].splitlines()
        collected: List[str] = []
        for line in lines:
            cleaned = line.strip()
            if not cleaned:
                if collected:
                    break
                continue
            if re.match(
                r"(?i)^(?:abstract|摘要|introduction|引言|doi\b|1[.、]\s)",
                cleaned,
            ):
                break
            collected.append(cleaned)
            if len(collected) >= 2:
                break
        raw = " ".join(collected)
    keywords: List[str] = []
    seen = set()
    for part in re.split(r"[;；,，、·]", raw):
        cleaned = _clean(part).strip(" .;；,，")
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        keywords.append(cleaned[:100])
        if len(keywords) >= MAX_KEYWORDS:
            break
    return keywords


def _fallback_title(filename: str) -> str:
    stem = _clean(Path(filename or "").stem)
    if not stem or GENERIC_TITLE_RE.match(stem):
        return ""
    if not re.search(r"[0-9A-Za-z一-鿿]", stem):
        return ""
    return stem[:MAX_TITLE_CHARS]


def parse_pdf_bytes(filename: str, raw: bytes) -> PdfParseResult:
    """Parse one PDF byte payload into bibliographic fields.

    ``PdfParseError`` is raised for empty/non-PDF input, encrypted files, and
    PDFs whose page structure cannot be read. Format-level degradation (scanned
    pages, missing fields) is reported through ``warnings`` instead.
    """
    if not raw:
        raise PdfParseError("文件为空，未找到可解析的 PDF 内容。")
    if b"%PDF-" not in raw[:1024]:
        raise PdfParseError("文件不是有效的 PDF（缺少 %PDF- 文件头），未导入。")

    try:
        from pypdf import PdfReader
    except ImportError:
        raise PdfParseError(
            "当前 Python 环境未安装 pypdf，无法解析 PDF；"
            "请先执行 pip install -r requirements.txt。"
        )

    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception:
        raise PdfParseError("PDF 文件损坏或结构无法解析，未导入。")

    try:
        encrypted = bool(reader.is_encrypted)
    except Exception:
        encrypted = False
    if encrypted:
        try:
            decrypted = bool(reader.decrypt(""))
        except Exception:
            decrypted = False
        if not decrypted:
            raise PdfParseError(
                "PDF 已加密，无法读取内容；请先解除加密后重试。"
            )

    try:
        page_count = len(reader.pages)
    except Exception:
        raise PdfParseError("PDF 页面结构损坏或无法读取，未导入。")
    if page_count < 1:
        raise PdfParseError("PDF 不包含任何页面，未导入。")

    warnings: List[str] = []
    page_texts: List[str] = []
    failed_pages: List[int] = []
    for index in range(min(page_count, MAX_TEXT_PAGES)):
        try:
            text = reader.pages[index].extract_text() or ""
        except Exception:
            text = ""
            failed_pages.append(index + 1)
        page_texts.append(text)
    if failed_pages:
        warnings.append(
            "第 %s 页文字提取失败；已尝试使用其余页面与元数据。"
            % "、".join(str(number) for number in failed_pages)
        )
    text_pages = sum(1 for text in page_texts if text.strip())
    first_page_text = page_texts[0] if page_texts else ""
    if text_pages == 0:
        warnings.append(
            "PDF 首页未提取到可复制文字（可能是扫描件）；"
            "仅能依据元数据或文件名降级入库，请人工核对。"
        )

    metadata = _metadata_map(reader)
    metadata_title = _first_metadata(metadata, ("title",))
    if metadata_title and not _is_plausible_title(metadata_title):
        warnings.append("PDF 元数据标题为空或不可用，已尝试从首页文本识别。")
        metadata_title = ""

    title = metadata_title
    if not title:
        title = _title_from_text(first_page_text)
    if not title:
        title = _fallback_title(filename)
        if title:
            warnings.append(
                "未能从 PDF 元数据或首页文本确定标题，"
                "已使用文件名作为标题：%s。请人工核对。" % title
            )
    if not title:
        warnings.append("未能确定 PDF 标题。")

    author_raw = _first_metadata(metadata, ("author", "authors"))[:MAX_AUTHOR_CHARS]
    authors = _split_authors(author_raw)
    if not authors:
        warnings.append("未识别到作者。")

    year, year_warning = _year_from_metadata(metadata)
    if year_warning:
        warnings.append(year_warning)
    if not year:
        year = _year_from_text(first_page_text)

    all_texts = [text for text in page_texts if text.strip()]
    doi = _extract_doi(metadata, all_texts)
    journal = _extract_journal(metadata)
    abstract, truncated = _extract_abstract(first_page_text)
    if truncated:
        warnings.append(
            "摘要超过 %d 个字符，已截断。" % MAX_ABSTRACT_CHARS
        )
    keywords = _extract_keywords(first_page_text)

    if not year:
        warnings.append("未识别到年份。")
    if not doi:
        warnings.append("未识别到 DOI。")
    if not abstract:
        warnings.append("未识别到摘要；已标记为缺摘要。")
    if not keywords:
        warnings.append("未识别到关键词。")

    record = PdfRecord(
        title=title,
        authors=authors,
        year=year,
        journal=journal,
        abstract=abstract,
        doi=doi,
        keywords=keywords,
        source_type="PDF",
        source_filename=filename,
    )
    return PdfParseResult(
        record=record,
        warnings=warnings,
        page_count=page_count,
        text_pages=text_pages,
    )
