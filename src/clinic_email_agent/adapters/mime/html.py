"""HTML sanitisation and hidden-content extraction (D17, S11, S14).

The parser never fetches remote content. Scripts, styles and other non-content
elements are removed; text hidden with CSS, HTML attributes, comments or
invisible Unicode characters is separated into ``hidden_segments`` so the model
never receives it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import tinycss2
from bs4 import BeautifulSoup, Tag
from bs4.element import Comment, NavigableString

from clinic_email_agent.domain.enums import HiddenSegmentKind
from clinic_email_agent.domain.models import HiddenSegment, Link

_REMOVED_TAGS = frozenset(
    {"script", "style", "head", "noscript", "template", "iframe", "object", "embed", "link", "meta"}
)
# Private-use markers survive line normalisation; ``run`` removes them and turns
# them into ``HiddenSegment.offset`` values for the operator UI.
_OFFSET_MARKER_OPEN = "\ue000"
_OFFSET_MARKER_CLOSE = "\ue001"
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "blockquote",
        "div",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tr",
        "ul",
    }
)

_ZERO_WIDTH_CHARS = frozenset({"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"})
_BIDI_CHARS = frozenset(chr(code) for code in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))
_TAG_CHAR_RANGE = range(0xE0000, 0xE0080)

_NAMED_COLOURS: dict[str, tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "grey": (128, 128, 128),
    "gray": (128, 128, 128),
    "silver": (192, 192, 192),
    "maroon": (128, 0, 0),
    "navy": (0, 0, 128),
    "teal": (0, 128, 128),
    "purple": (128, 0, 128),
    "orange": (255, 165, 0),
    "transparent": (255, 255, 255),
}

_SIMPLE_SELECTOR_RE = re.compile(
    r"^(?P<tag>[a-zA-Z][\w-]*)?(?:#(?P<id>[\w-]+))?(?:\.(?P<cls>[\w-]+))?$"
)
_URL_HOST_RE = re.compile(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", re.IGNORECASE)
_COLOUR_TOKEN_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|\b[a-zA-Z]+\b")
_PX_VALUE_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(px)?")
_WHITE_THRESHOLD = 250
_MAX_CHANNEL = 255
_MIN_RGB_CHANNELS = 3
_SHORT_HEX_LENGTH = 3
_OPAQUE_EPSILON = 0.01
_MAX_PX_HIDDEN = 1.0
_MIN_OFFSCREEN_PX = 999.0


@dataclass(frozen=True)
class HtmlResult:
    """Visible text, hidden segments, links and non-fatal warnings."""

    visible_text: str
    hidden_segments: list[HiddenSegment] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class _SelectorRule:
    selector: str
    declarations: dict[str, str] = field(default_factory=dict)


def normalise_colour(value: str) -> tuple[int, int, int] | None:  # noqa: PLR0911
    """Normalise ``#rgb``/``#rrggbb``/``rgb()``/named colours to an RGB tuple."""
    text = value.strip().lower()
    if not text:
        return None
    if text in _NAMED_COLOURS:
        return _NAMED_COLOURS[text]
    if text.startswith("#"):
        digits = text[1:]
        if len(digits) == _SHORT_HEX_LENGTH:
            try:
                return (
                    int(digits[0] * 2, 16),
                    int(digits[1] * 2, 16),
                    int(digits[2] * 2, 16),
                )
            except ValueError:
                return None
        if len(digits) in {6, 8}:
            try:
                return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))
            except ValueError:
                return None
        return None
    match = re.fullmatch(r"rgba?\(([^)]*)\)", text)
    if match is not None:
        parts = [part.strip() for part in match.group(1).split(",")]
        if len(parts) < _MIN_RGB_CHANNELS:
            return None
        try:
            channels = [round(float(part.rstrip("%"))) for part in parts[:3]]
        except ValueError:
            return None
        if any(channel < 0 or channel > _MAX_CHANNEL for channel in channels):
            return None
        return (channels[0], channels[1], channels[2])
    return None


def _extract_colour(value: str) -> tuple[int, int, int] | None:
    direct = normalise_colour(value)
    if direct is not None:
        return direct
    for token in _COLOUR_TOKEN_RE.findall(value):
        colour = normalise_colour(token)
        if colour is not None:
            return colour
    return None


def _parse_declarations(css_text: str) -> dict[str, str]:
    declarations: dict[str, str] = {}
    try:
        nodes = tinycss2.parse_declaration_list(css_text, skip_comments=True, skip_whitespace=True)
    except (TypeError, ValueError):
        return declarations
    for node in nodes:
        if node.type != "declaration":
            continue
        name = getattr(node, "lower_name", "") or str(node.name).lower()
        value = tinycss2.serialize(node.value).strip()
        declarations[name] = value
    return declarations


def _match_selector(element: Tag, selector: str) -> bool | None:
    match = _SIMPLE_SELECTOR_RE.fullmatch(selector.strip())
    if match is None:
        return None
    tag_name = match.group("tag")
    element_id = match.group("id")
    class_name = match.group("cls")
    if tag_name is None and element_id is None and class_name is None:
        return None
    if tag_name is not None and element.name != tag_name.lower():
        return False
    if element_id is not None and element.get("id") != element_id:
        return False
    if class_name is not None:
        classes: list[str] | str = element.get("class") or []
        if isinstance(classes, str):
            classes = classes.split()
        if class_name not in classes:
            return False
    return True


def _parse_style_rules(soup: BeautifulSoup) -> tuple[list[_SelectorRule], list[str]]:
    rules: list[_SelectorRule] = []
    warnings: list[str] = []
    for style in soup.find_all("style"):
        css = style.string or style.get_text() or ""
        try:
            parsed = tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True)
        except (TypeError, ValueError):
            warnings.append("style_parse_error")
            continue
        for node in parsed:
            if getattr(node, "type", "") != "qualified-rule":
                continue
            selectors = tinycss2.serialize(node.prelude).split(",")
            declarations = _parse_declarations(tinycss2.serialize(node.content))
            for raw_selector in selectors:
                selector = raw_selector.strip()
                if not selector or _SIMPLE_SELECTOR_RE.fullmatch(selector) is None:
                    warnings.append(f"unsupported selector: {selector}")
                    continue
                rules.append(_SelectorRule(selector=selector, declarations=dict(declarations)))
    return rules, warnings


class _Extractor:
    def __init__(self, soup: BeautifulSoup, rules: list[_SelectorRule]) -> None:
        self._soup = soup
        self._rules = rules
        self._declaration_cache: dict[int, dict[str, str]] = {}
        self.hidden: list[HiddenSegment] = []
        self.links: list[Link] = []

    def declarations(self, element: Tag) -> dict[str, str]:
        key = id(element)
        cached = self._declaration_cache.get(key)
        if cached is not None:
            return cached
        merged: dict[str, str] = {}
        for rule in self._rules:
            if _match_selector(element, rule.selector):
                merged.update(rule.declarations)
        inline = element.get("style")
        if isinstance(inline, str):
            merged.update(_parse_declarations(inline))
        self._declaration_cache[key] = merged
        return merged

    def _own_background(self, declarations: dict[str, str]) -> tuple[int, int, int] | None:
        for name in ("background-color", "background"):
            value = declarations.get(name)
            if value:
                colour = _extract_colour(value)
                if colour is not None:
                    return colour
        return None

    def _effective_background(
        self, element: Tag, declarations: dict[str, str]
    ) -> tuple[int, int, int] | None:
        own = self._own_background(declarations)
        if own is not None:
            return own
        parent = element.parent
        while isinstance(parent, Tag):
            colour = self._own_background(self.declarations(parent))
            if colour is not None:
                return colour
            parent = parent.parent
        return None

    @staticmethod
    def _numeric(value: str | None) -> float | None:
        if value is None:
            return None
        match = _PX_VALUE_RE.search(value.strip())
        if match is None:
            return None
        return float(match.group(1))

    def hidden_technique(self, element: Tag) -> str | None:  # noqa: PLR0911, PLR0912
        if element.has_attr("hidden"):
            return "hidden attribute"
        declarations = self.declarations(element)
        display = declarations.get("display", "").strip().lower()
        if display == "none":
            return "display:none"
        visibility = declarations.get("visibility", "").strip().lower()
        if visibility in {"hidden", "collapse"}:
            return f"visibility:{visibility}"
        opacity = self._numeric(declarations.get("opacity"))
        if opacity is not None and opacity <= _OPAQUE_EPSILON:
            return "opacity:0"
        font_size = self._numeric(declarations.get("font-size"))
        if font_size is not None and font_size <= _MAX_PX_HIDDEN:
            return "font-size:0"
        overflow = declarations.get("overflow", "").strip().lower()
        if "hidden" in overflow:
            for name in ("height", "max-height", "width"):
                value = self._numeric(declarations.get(name))
                if value is not None and value == 0:
                    return f"{name}:0 overflow:hidden"
        text_indent = self._numeric(declarations.get("text-indent"))
        if text_indent is not None and text_indent <= -_MIN_OFFSCREEN_PX:
            return "text-indent off-screen"
        position = declarations.get("position", "").strip().lower()
        if position in {"absolute", "fixed"}:
            left = self._numeric(declarations.get("left"))
            top = self._numeric(declarations.get("top"))
            if (left is not None and left <= -_MIN_OFFSCREEN_PX) or (
                top is not None and top <= -_MIN_OFFSCREEN_PX
            ):
                return "position off-screen"
        clip = re.sub(r"\s+", "", declarations.get("clip", "").lower())
        if re.fullmatch(r"rect\(0(?:px)?(?:,0(?:px)?){3}\)", clip):
            return "clip:rect(0,0,0,0)"
        clip_path = re.sub(r"\s+", "", declarations.get("clip-path", "").lower())
        if clip_path.startswith("inset(100"):
            return "clip-path:inset(100%)"
        colour = _extract_colour(declarations.get("color", ""))
        if colour is not None:
            background = self._effective_background(element, declarations)
            if background is not None and colour == background:
                return f"color {colour} on {background}"
            if background is None and all(channel >= _WHITE_THRESHOLD for channel in colour):
                return "white text without declared background"
        return None

    @staticmethod
    def clean_invisibles(text: str) -> tuple[str, list[HiddenSegment]]:
        cleaned: list[str] = []
        first_visible_index: dict[HiddenSegmentKind, int] = {}
        zero_width: list[str] = []
        bidi: list[str] = []
        tags: list[str] = []
        for char in text:
            kind: HiddenSegmentKind | None = None
            if char in _ZERO_WIDTH_CHARS:
                kind = HiddenSegmentKind.ZERO_WIDTH
                zero_width.append(char)
            elif char in _BIDI_CHARS:
                kind = HiddenSegmentKind.BIDI
                bidi.append(char)
            elif ord(char) in _TAG_CHAR_RANGE:
                kind = HiddenSegmentKind.TAG_CHARS
                tags.append(char)
            if kind is not None:
                first_visible_index.setdefault(kind, len(cleaned))
                continue
            cleaned.append(char)
        segments: list[HiddenSegment] = []
        if zero_width:
            segments.append(
                HiddenSegment(
                    kind=HiddenSegmentKind.ZERO_WIDTH,
                    text="".join(zero_width),
                    technique="zero-width characters",
                    offset=first_visible_index[HiddenSegmentKind.ZERO_WIDTH],
                )
            )
        if bidi:
            segments.append(
                HiddenSegment(
                    kind=HiddenSegmentKind.BIDI,
                    text="".join(bidi),
                    technique="bidi control characters",
                    offset=first_visible_index[HiddenSegmentKind.BIDI],
                )
            )
        if tags:
            decoded = "".join(chr(ord(char) - 0xE0000) for char in tags)
            segments.append(
                HiddenSegment(
                    kind=HiddenSegmentKind.TAG_CHARS,
                    text=decoded,
                    technique="unicode tag characters",
                    offset=first_visible_index[HiddenSegmentKind.TAG_CHARS],
                )
            )
        return "".join(cleaned), segments

    def _collect_links(self, element: Tag) -> None:
        for anchor in element.find_all("a", href=True):
            href = str(anchor.get("href") or "").strip()
            if not href:
                continue
            anchor_text = anchor.get_text(" ", strip=True)
            host = anchor_text.strip()
            host_match = _URL_HOST_RE.search(host)
            domain_match = re.match(r"^[a-z][a-z0-9+.-]*://([^/]+)", href, re.IGNORECASE)
            domain = (domain_match.group(1) if domain_match else href).split("/")[0].lower()
            source = _URL_HOST_RE.search(href)
            if domain and not domain_match:
                domain = source.group(1).lower() if source else domain
            self.links.append(
                Link(
                    text=anchor_text,
                    href=href,
                    domain=domain,
                    display_domain=host_match.group(1).lower() if host_match else None,
                )
            )

    def _hidden_marker(self, segment: HiddenSegment) -> str:
        """Register a hidden segment and return the marker for its position."""
        self.hidden.append(segment)
        return f"{_OFFSET_MARKER_OPEN}{len(self.hidden) - 1:04d}{_OFFSET_MARKER_CLOSE}"

    def _append_hidden(self, parts: list[str], segment: HiddenSegment) -> None:
        """Record a hidden segment and leave a marker where it appeared."""
        parts.append(self._hidden_marker(segment))

    def _visible_chunks(self, cleaned: str, segments: list[HiddenSegment]) -> list[str]:
        """Insert one position marker per hidden segment into the visible text."""
        chunks: list[str] = []
        cursor = 0
        for segment in sorted(segments, key=lambda item: item.offset or 0):
            position = segment.offset or 0
            position = max(cursor, min(position, len(cleaned)))
            chunks.append(cleaned[cursor:position])
            chunks.append(self._hidden_marker(segment))
            cursor = position
        chunks.append(cleaned[cursor:])
        return chunks

    def _resolve_offsets(self, text: str) -> tuple[str, dict[int, int]]:
        """Remove offset markers and return their positions in the visible text."""
        found: list[tuple[int, str, int]] = []
        for index in range(len(self.hidden)):
            marker = f"{_OFFSET_MARKER_OPEN}{index:04d}{_OFFSET_MARKER_CLOSE}"
            position = text.find(marker)
            if position >= 0:
                found.append((index, marker, position))
        offsets: dict[int, int] = {}
        removed = 0
        for index, marker, position in sorted(found, key=lambda item: item[2]):
            offsets[index] = position - removed
            removed += len(marker)
            text = text.replace(marker, "", 1)
        return text, offsets

    def _render_children(self, element: Tag, parts: list[str]) -> None:  # noqa: PLR0912
        for child in element.children:
            if isinstance(child, Comment):
                text = str(child).strip()
                if text:
                    self._append_hidden(
                        parts,
                        HiddenSegment(
                            kind=HiddenSegmentKind.COMMENT,
                            text=text,
                            technique="HTML comment",
                        ),
                    )
                continue
            if isinstance(child, NavigableString):
                cleaned, segments = self.clean_invisibles(str(child))
                if segments:
                    parts.extend(self._visible_chunks(cleaned, segments))
                else:
                    parts.append(cleaned)
                continue
            if not isinstance(child, Tag):
                continue
            if child.name in _REMOVED_TAGS:
                continue
            technique = self.hidden_technique(child)
            if technique is not None:
                text = child.get_text(" ", strip=True)
                if text:
                    self._append_hidden(
                        parts,
                        HiddenSegment(
                            kind=(
                                HiddenSegmentKind.ATTRIBUTE
                                if technique == "hidden attribute"
                                else HiddenSegmentKind.CSS
                            ),
                            text=text,
                            technique=technique,
                        ),
                    )
                continue
            if child.name == "br":
                parts.append("\n")
            elif child.name in {"td", "th"}:
                self._render_children(child, parts)
                parts.append(" | ")
            elif child.name in _BLOCK_TAGS:
                parts.append("\n")
                self._render_children(child, parts)
                parts.append("\n")
            else:
                self._render_children(child, parts)

    def run(self) -> HtmlResult:
        self._collect_links(self._soup)
        parts: list[str] = []
        self._render_children(self._soup, parts)
        raw = "".join(parts)
        lines: list[str] = []
        for line in raw.splitlines():
            normalised = re.sub(r"[ \t\f\v]+", " ", line).strip()
            normalised = normalised.rstrip("|").rstrip()
            if normalised:
                lines.append(normalised)
        visible_text, offsets = self._resolve_offsets("\n".join(lines))
        hidden = [
            segment.model_copy(update={"offset": offsets.get(index, segment.offset)})
            for index, segment in enumerate(self.hidden)
        ]
        return HtmlResult(
            visible_text=visible_text,
            hidden_segments=hidden,
            links=list(self.links),
        )


def clean_invisibles(text: str) -> tuple[str, list[HiddenSegment]]:
    """Remove invisible characters from plain text and report them (D17)."""
    return _Extractor.clean_invisibles(text)


def html_to_text(html: str) -> HtmlResult:
    """Convert HTML to sanitised visible text plus hidden segments and links."""
    if not html.strip():
        return HtmlResult(visible_text="")
    soup = BeautifulSoup(html, "html.parser")
    rules, warnings = _parse_style_rules(soup)
    extractor = _Extractor(soup, rules)
    result = extractor.run()
    return HtmlResult(
        visible_text=result.visible_text,
        hidden_segments=result.hidden_segments,
        links=result.links,
        warnings=warnings,
    )
