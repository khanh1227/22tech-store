"""Vietnamese accent-insensitive search normalization, auto-tags, and synonyms (DB-free)."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional

_WS_RE = re.compile(r"\s+")
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Conversational filler words stripped when a natural-language query has other terms.
_SEARCH_STOPWORDS = frozenset({
    "tim", "kiem", "toi", "minh", "ban", "muon", "mua", "can", "xem",
    "loai", "cai", "chiec", "san", "pham", "nao", "gi", "dum", "giup",
    "voi", "nha", "nhe", "a", "gia", "re", "tot", "dep", "ben", "xin",
    "hang", "dong", "mau", "cho",
})

# Phrase & token synonym groups (all ASCII-normalized). Longer phrases are matched first.
_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("ram", "ddr4", "ddr5", "ddr3", "bo nho", "bo nho trong", "sodimm", "dimm", "memory"),
    ("vga", "gpu", "card man hinh", "card do hoa", "geforce", "rtx", "gtx", "radeon"),
    ("o cung", "ssd", "nvme", "hdd", "luu tru", "storage"),
    ("cpu", "vi xu ly", "bo xu ly", "chip", "ryzen", "core i", "athlon", "xeon"),
    ("mainboard", "main", "bo mach chu", "motherboard"),
    ("nguon", "bo nguon", "psu", "nguon may tinh"),
    ("tan nhiet", "cooler", "aio", "quat tan nhiet"),
    ("case", "vo may", "thung may"),
    ("laptop", "may tinh xach tay", "notebook"),
    ("may tinh de ban", "desktop", "may bo", "prebuilt", "mini pc"),
    ("man hinh cong", "curved"),
    ("man hinh", "monitor"),
    ("ban phim co", "mechanical"),
    ("ban phim", "keyboard"),
    ("lot chuot", "ban di chuot", "mousepad"),
    ("chuot", "mouse"),
    ("tai nghe chup tai", "over-ear"),
    ("tai nghe nhet tai", "tws", "true wireless"),
    ("tai nghe", "headphone", "headphones", "earbuds", "earphone"),
    ("chong on", "anc"),
    ("webcam", "camera", "facecam"),
    ("micro", "microphone", "thu am"),
    ("loa", "speaker", "speakers"),
    ("tay cam", "gamepad", "controller"),
    ("ghe", "chair", "ghe cong thai hoc"),
    ("hub", "bo chia cong", "cong chuyen doi", "adapter"),
    ("khong day", "wireless", "bluetooth", "tws"),
    ("choi game", "gaming", "esports"),
    ("do hoa", "workstation", "designer"),
    ("van phong", "hoc tap"),
)

_PHRASE_TO_SYNONYMS: dict[str, list[str]] = {}
for _group in _SYNONYM_GROUPS:
    _group_list = list(_group)
    for _term in _group:
        _PHRASE_TO_SYNONYMS[_term] = _group_list

_MAX_PHRASE_WORDS = max(len(p.split(" ")) for p in _PHRASE_TO_SYNONYMS)

# Compiled auto-tagging rules evaluated against normalized product fields.
_TAG_PATTERNS: tuple[tuple[re.Pattern[str], str, bool], ...] = (
    # (pattern, tags, non_laptop_only)
    (
        re.compile(r"\b(?:ddr[345]|so-?dimm|dimm|ram|vengeance|fury beast)\b"),
        "ram bo nho bo nho trong memory",
        False,
    ),
    (
        re.compile(r"\b(?:geforce|rtx|gtx|radeon|rx\s*\d+|gpu)\b"),
        "card do hoa card man hinh vga gpu",
        True,
    ),
    (
        re.compile(r"nvmessd|\b(?:nvme|ssd|hdd|990 pro|sn850x)\b"),
        "o cung ssd nvme luu tru storage",
        False,
    ),
    (
        re.compile(r"\b(?:ryzen|core\s*i[3579]|i[3579]\s*\d+|athlon|xeon|cpu)\b"),
        "cpu vi xu ly bo xu ly chip",
        True,
    ),
    (
        re.compile(r"\b(?:b650|b760|b660|z790|x670|aorus|strix\s*b\d+|mpg\s*z\d+|mainboard|motherboard)\b"),
        "mainboard main bo mach chu motherboard",
        False,
    ),
    (
        re.compile(r"\b(?:80 plus|rm750|1000w|850w|750w|650w|psu|seasonic|modular)\b"),
        "nguon bo nguon psu nguon may tinh",
        False,
    ),
    (
        re.compile(r"\b(?:aio|240mm|360mm|nh-d15|noctua|deepcool|lt520|cooler|tan nhiet)\b"),
        "tan nhiet quat tan nhiet cooler fan",
        False,
    ),
    (
        re.compile(r"\b(?:mid-tower|full-tower|h5 flow|kinh cuong luc|case)\b"),
        "case vo may thung may",
        True,
    ),
    (
        re.compile(r"\b(?:laptop|macbook|ultrabook|zenbook|vivobook|thinkpad|xps|spectre|katana|predator|legion|workstation)\b"),
        "laptop may tinh xach tay notebook",
        False,
    ),
    (
        re.compile(r"\bmacbook\b"),
        "mac apple",
        False,
    ),
    (
        re.compile(r"\b(?:prebuilt|nuc|imac|mini pc|pc)\b"),
        "pc may tinh de ban desktop may bo",
        False,
    ),
    (
        re.compile(r"\b(?:man hinh|monitor|ultrasharp|zenscreen|dualup|ultragear|zowie|odyssey|colorpro|curveview|widedesk|aoc)\b"),
        "man hinh monitor",
        False,
    ),
    (
        re.compile(r"\b(?:curved|man cong|man hinh cong)\b"),
        "man hinh cong curved",
        False,
    ),
    (
        re.compile(r"\b(?:keyboard|ban phim|keychron|akko|blackwidow|tkl|mechanical)\b"),
        "ban phim keyboard",
        False,
    ),
    (
        re.compile(r"\b(?:mechanical|ban phim co)\b"),
        "ban phim co mechanical",
        False,
    ),
    (
        re.compile(r"\b(?:mousepad|ban di chuot|qck)\b"),
        "lot chuot ban di chuot mousepad",
        False,
    ),
    (
        re.compile(r"\b(?:mouse|chuot|g502|mx master|deathadder)\b"),
        "chuot mouse",
        False,
    ),
    (
        re.compile(r"\b(?:headphone|headphones|earbuds|tws|tai nghe|blackshark|wh-1000\w*|wf-1000\w*)\b"),
        "tai nghe headphone earphone",
        False,
    ),
    (
        re.compile(r"\b(?:tws|true wireless)\b"),
        "tai nghe nhet tai khong day",
        False,
    ),
    (
        re.compile(r"\b(?:over-ear|chup tai)\b"),
        "tai nghe chup tai",
        False,
    ),
    (
        re.compile(r"\banc\b"),
        "chong on anc",
        False,
    ),
    (
        re.compile(r"\b(?:webcam|facecam)\b"),
        "webcam camera",
        False,
    ),
    (
        re.compile(r"\b(?:microphone|micro|quadcast)\b"),
        "micro mic thu am",
        False,
    ),
    (
        re.compile(r"\b(?:speaker|speakers|loa|g2000)\b"),
        "loa speaker am thanh",
        False,
    ),
    (
        re.compile(r"\b(?:chair|ghe)\b"),
        "ghe ghe cong thai hoc",
        False,
    ),
    (
        re.compile(r"\b(?:xbox|tay cam|gamepad|controller)\b"),
        "tay cam gamepad controller choi game",
        False,
    ),
    (
        re.compile(r"\b(?:powerhub|7-in-1|usb-c)\b"),
        "hub cong chuyen doi bo chia cong adapter",
        False,
    ),
    (
        re.compile(r"\bstream deck\b"),
        "stream deck ban dieu khien livestream",
        False,
    ),
    (
        re.compile(r"\b(?:wireless|bluetooth|tws|khong day|hyperspeed|mx master)\b"),
        "khong day wireless bluetooth",
        False,
    ),
    (
        re.compile(r"\b(?:gaming|choi game|predator|legion|katana|esports|rog|rtx|geforce|radeon|144hz|240hz|blackshark|g502|deathadder|quadcast)\b"),
        "gaming choi game",
        False,
    ),
    (
        re.compile(r"\b(?:mx master|p2422h|ultrasharp|thinkpad|zenbook|vivobook|macbook air|webcam|facecam)\b"),
        "van phong hoc tap",
        False,
    ),
    (
        re.compile(r"\b(?:workstation|colorpro|ultrasharp|dualup|macbook pro)\b"),
        "do hoa workstation designer",
        False,
    ),
)


def slugify_product_name(name: Optional[str]) -> str:
    """Convert Vietnamese product name into URL-safe lowercase ASCII slug."""
    norm = normalize_search_text(name)
    if not norm:
        return "san-pham"
    slug = _SLUG_NON_ALNUM_RE.sub("-", norm).strip("-")
    return slug or "san-pham"


def normalize_search_text(text: Optional[str]) -> str:
    """Lowercase text, replace đ/Đ -> d, strip combining diacritics, collapse whitespace."""
    if not text:
        return ""
    replaced = text.replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    lowered = stripped.lower()
    return _WS_RE.sub(" ", lowered).strip()


def tokenize_search_query(query: Optional[str]) -> list[str]:
    """Split normalized query into clean search tokens."""
    norm = normalize_search_text(query)
    if not norm:
        return []
    return [tok for tok in norm.split(" ") if tok]


def expand_search_query_groups(query: Optional[str]) -> list[list[str]]:
    """Parse query into synonym OR-groups while filtering conversational stopwords."""
    raw_tokens = tokenize_search_query(query)
    if not raw_tokens:
        return []

    filtered = [t for t in raw_tokens if t not in _SEARCH_STOPWORDS]
    tokens = filtered if filtered else raw_tokens

    groups: list[list[str]] = []
    idx = 0
    n = len(tokens)
    while idx < n:
        matched_group: Optional[list[str]] = None
        matched_len = 1
        for size in range(min(_MAX_PHRASE_WORDS, n - idx), 0, -1):
            phrase = " ".join(tokens[idx : idx + size])
            if phrase in _PHRASE_TO_SYNONYMS:
                matched_group = _PHRASE_TO_SYNONYMS[phrase]
                matched_len = size
                break
        if matched_group is not None:
            groups.append(matched_group)
            idx += matched_len
        else:
            groups.append([tokens[idx]])
            idx += 1
    return groups


def infer_product_search_tags(
    normalized_blob: str,
    *,
    normalized_category: str = "",
    normalized_name_sku: Optional[str] = None,
) -> list[str]:
    """Infer helpful category, component, and usage tags from normalized product fields."""
    if not normalized_blob:
        return []
    is_laptop = normalized_category == "laptop" or "macbook" in normalized_blob
    head_text = normalized_name_sku if normalized_name_sku is not None else normalized_blob

    tags: list[str] = []
    seen: set[str] = set()
    for pattern, tag_str, non_laptop_only in _TAG_PATTERNS:
        if non_laptop_only and is_laptop:
            continue
        target = head_text if non_laptop_only else normalized_blob
        if pattern.search(target):
            for tok in tag_str.split():
                if tok not in seen:
                    seen.add(tok)
                    tags.append(tok)
    return tags


def build_product_search_text(
    *,
    name: str,
    brand: Optional[str] = None,
    category_name: Optional[str] = None,
    variant_skus: Iterable[str] = (),
    variant_names: Iterable[str] = (),
    variant_attributes: Iterable[str] = (),
) -> str:
    """Build normalized searchable text blob from product, category, variants, and auto-tags."""
    parts: list[str] = [name]
    if brand:
        parts.append(brand)
    if category_name:
        parts.append(category_name)
    skus = [s for s in variant_skus if s]
    vnames = [n for n in variant_names if n]
    vattrs = [a for a in variant_attributes if a]
    parts.extend(skus)
    parts.extend(vnames)
    parts.extend(vattrs)

    base = normalize_search_text(" ".join(parts))
    norm_cat = normalize_search_text(category_name)
    norm_head = normalize_search_text(" ".join([name, brand or "", category_name or "", *skus]))
    extra_tags = infer_product_search_tags(
        base,
        normalized_category=norm_cat,
        normalized_name_sku=norm_head,
    )
    if not extra_tags:
        return base
    return normalize_search_text(f"{base} {' '.join(extra_tags)}")
