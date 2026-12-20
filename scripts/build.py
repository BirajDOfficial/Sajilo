#!/usr/bin/env python3
"""
SAJILO v2 Static Website Builder & Automated Quality Validator (Phase 4)
- Compiles shared DRY bilingual templates (/src/pages/*.html) into pure single-language static routes:
    * 5 English canonical routes (/, /sajilobazar/, /sajilobiovet/, /biratbiotech/, /contact/) + /404.html
    * 5 Nepali canonical routes (/ne/, /ne/sajilobazar/, /ne/sajilobiovet/, /ne/biratbiotech/, /ne/contact/) + /ne/404.html
- Strips opposite-language DOM nodes & unwraps [data-i18n] spans (~45-50% leaner HTML, zero crawler text soup).
- Emits reciprocal hreflang (en, ne, x-default), Speculation Rules prerendering, localized Open Graph & JSON-LD,
  SHA-256 asset hashes, and runs strict Phase 2 + 3 + 4 automated verification.
"""
import datetime
import hashlib
import html
import html.parser
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = BASE_DIR / "src"
ASSETS_DIR = BASE_DIR / "assets"
SITE_DIR = BASE_DIR / "site"

NAV_KEYS = ["HOME", "BAZAR", "BIOVET", "BIOTECH", "CONTACT"]
VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img",
    "input", "link", "meta", "param", "source", "track", "wbr",
})

NEPALI_BREADCRUMB_NAMES = {
    "HOME": "सजिलो (SAJILO)",
    "BAZAR": "सजिलो बजार",
    "BIOVET": "सजिलो बायो भेट",
    "BIOTECH": "विराट बायो-टेक",
    "CONTACT": "सम्पर्क र स्थानहरू",
}

NEPALI_OG_IMAGE_ALTS = {
    "HOME": "सजिलो (SAJILO) | सजिलो बजार, सजिलो बायो भेट र विराट बायो-टेक | कोशी प्रदेश, नेपाल",
    "BAZAR": "सजिलो बजार | कञ्चनबारी, विराटनगर-४, मोरङमा सुपरमार्केट र दैनिक खाद्यान्न",
    "BIOVET": "सजिलो बायो भेट | विराटनगर, कोशी प्रदेशमा पशु औषधि, ग्रोवेल माछा दाना र गाई म्याट आयातकर्ता",
    "BIOTECH": "विराट बायो-टेक | ग्रामथान-१, मोरङमा ‘सजिलो मल’ २५ के.जी. र ५ के.जी. १००% अर्गानिक गँड्यौला मल",
    "CONTACT": "सजिलो सम्पर्क र स्थान निर्देशिका | सजिलो बजार, सजिलो बायो भेट र विराट बायो-टेक",
    "": "सजिलो (SAJILO) | आधिकारिक निर्देशिका",
}

NEPALI_ARIA_LABELS = {
    "SAJILO Home": "सजिलो गृहपृष्ठ",
    "Main Navigation": "मुख्य नेभिगेसन",
    "Language Switcher / भाषा छनोट": "भाषा छनोट / Language Switcher",
    "Breadcrumb": "ब्रेडक्रम्ब नेभिगेसन",
    "SAJILO Quick Directory": "सजिलो संक्षिप्त निर्देशिका",
    "Quick Dial by Business": "व्यवसायअनुसार सिधा सम्पर्क",
    "Cross-section diagram of a heavy-duty rubber cow mat showing anti-slip top texture, cushioned high-density rubber core, and underside drainage grooves":
        "चिप्लन नदिने माथिल्लो बनावट, बाक्लो रबरको बीचको तह र तलपट्टि पानी बग्ने नाली देखाइएको गाई-भैँसी रबर म्याटको चित्र",
}

HTML_COMMENT_RE = re.compile(r"\n?[ \t]*<!--.*?-->", re.DOTALL)
UNRESOLVED_TOKEN_RE = re.compile(r"\{\{[A-Z0-9_.:-]+\}\}")
JSONLD_SCRIPT_RE = re.compile(
    r'(<script[^>]*type=["\']application/ld\+json["\'][^>]*>)(.*?)(</script>)',
    re.IGNORECASE | re.DOTALL,
)
SPECULATION_SCRIPT_RE = re.compile(
    r'<script[^>]*type=["\']speculationrules["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
FAQ_ARTICLE_RE = re.compile(
    r'<article\s+class="faq-item"[^>]*>\s*<h3>(.*?)</h3>\s*<p>(.*?)</p>\s*</article>',
    re.IGNORECASE | re.DOTALL,
)
TAG_STRIP_RE = re.compile(r"<[^>]+>")

# Hard-fail strings that must NEVER appear anywhere in compiled /site text output
HARD_FORBIDDEN_STRINGS = [
    ("460302", "Removed Birat Bio-Tech landline 021-460302"),
    ("26.4869303", "Removed street-level Sajilo Bio Vet latitude"),
    ("87.2783141", "Removed street-level Sajilo Bio Vet longitude"),
    ("Casca", "Removed Casca product brand"),
    ("Casmin", "Removed Casmin product"),
    ("Cascal", "Removed Cascal product"),
    ("Casliv", "Removed Casliv product"),
    ("parentOrganization", "Forbidden corporate hierarchy property (parentOrganization)"),
    ("subOrganization", "Forbidden corporate hierarchy property (subOrganization)"),
    ("/#organization", "Forbidden #organization @id (use Anti-Fusion Brand #brand)"),
    ("vermicompost-warehouse", "Discontinued Soil-Mal bag visible in vermicompost-warehouse photo"),
    ("en_NP", "Invalid Open Graph locale en_NP (use en_US / ne_NP)"),
    ("बिराज", "Misspelled owner name बिराज (must be विराज)"),
    ("तपाईं", "Non-Academy spelling तपाईं (must be तपाईँ)"),
    ("श्रृंगार", "Non-standard spelling श्रृंगार (must be शृङ्गार)"),
    ("data-i18n=", "Uncompiled [data-i18n] attribute leaked into compiled HTML"),
    ("data-title-en=", "Unstripped [data-title-en] attribute leaked into compiled HTML"),
    ("data-title-ne=", "Unstripped [data-title-ne] attribute leaked into compiled HTML"),
    ("data-desc-en=", "Unstripped [data-desc-en] attribute leaked into compiled HTML"),
    ("data-desc-ne=", "Unstripped [data-desc-ne] attribute leaked into compiled HTML"),
]

# Phase-3 + Phase-4 SEO, Schema & Nepali Orthography Rules (hard-fail errors)
HARD_FORBIDDEN_PATTERNS = [
    (re.compile(r"उर्वर\s*माटो|Urvar\s*Mato|तयारी\s*माटो|Ready[- ]to[- ]Use\s+Soil|Ready\s+Soil|soil[- ]mal", re.I), "Discontinued Soil-Mal mix reference"),
    (re.compile(r'"@type"\s*:\s*"Product"'), 'Schema @type "Product" (triggers GSC price errors)'),
    (re.compile(r'"@type"\s*:\s*"Offer"\b'), 'Schema @type "Offer" without price'),
    (re.compile(r"सजिलोअन्तर्गत|ब्रान्डअन्तर्गत"), "Joined Nepali postposition अन्तर्गत"),
    (re.compile(r"के\.जी\.\s+का"), "Split Nepali genitive के.जी. का (should be के.जी.का)"),
    (re.compile(r"\bfcr\b|feed\s+conversion\s+ratio", re.I), "Unprinted FCR claim"),
]

HEAD_RE = re.compile(r"<head\b[^>]*>(.*?)</head>", re.IGNORECASE | re.DOTALL)
TITLE_TAG_RE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)
META_DESC_RE = re.compile(r'<meta\s+name=["\']description["\']\s+content=["\'](.*?)["\']\s*/?>', re.IGNORECASE | re.DOTALL)
CANONICAL_RE = re.compile(r'<link\s+rel=["\']canonical["\']\s+href=["\'](.*?)["\']', re.IGNORECASE)
HREFLANG_RE = re.compile(r'<link\s+rel=["\']alternate["\']\s+hreflang=["\']([^"\']+)["\']\s+href=["\']([^"\']+)["\']', re.IGNORECASE)
OG_LOCALE_RE = re.compile(r'<meta\s+property=["\']og:locale["\']\s+content=["\']([^"\']+)["\']', re.IGNORECASE)
OG_URL_RE = re.compile(r'<meta\s+property=["\']og:url["\']\s+content=["\']([^"\']+)["\']', re.IGNORECASE)
LIQUOR_AD_POLICY_RE = re.compile(r"\b(?:liquor|alcohol|whisky|whiskey|spirits|beer|vodka|rum)\b|मदिरा|रक्सी", re.IGNORECASE)

CANONICAL_SLUGS = ["/", "/sajilobazar/", "/sajilobiovet/", "/biratbiotech/", "/contact/"]


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def sha256_short(path: Path, length: int = 8) -> str:
    if not path.exists():
        return "0" * length
    return hashlib.sha256(path.read_bytes()).hexdigest()[:length]


def flatten_config(data, prefix="") -> dict:
    tokens = {}
    if isinstance(data, dict):
        for k, v in data.items():
            key = f"{prefix}.{k}" if prefix else k
            tokens.update(flatten_config(v, key))
    elif isinstance(data, (str, int, float)):
        tokens[prefix] = str(data)
    return tokens


def normalize_src_special_files():
    """Auto-fix accidental .txt suffixes added by browsers/OS on _headers or _redirects."""
    for special in ("_headers", "_redirects"):
        txt_variant = SRC_DIR / f"{special}.txt"
        clean_target = SRC_DIR / special
        if txt_variant.exists() and not clean_target.exists():
            txt_variant.rename(clean_target)


def clean_and_sync_assets() -> dict:
    """Wipe /site completely for a deterministic clean build, then copy /assets + /src/css + /src/js."""
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    SITE_DIR.mkdir(parents=True, exist_ok=True)

    dest_assets = SITE_DIR / "assets"
    shutil.copytree(ASSETS_DIR, dest_assets)

    favicon_src = ASSETS_DIR / "brand" / "favicon.ico"
    if favicon_src.exists():
        shutil.copy2(favicon_src, SITE_DIR / "favicon.ico")
        dup_favicon = dest_assets / "brand" / "favicon.ico"
        if dup_favicon.exists():
            dup_favicon.unlink()

    # Never ship discontinued Urvar Mato warehouse photo even if left in an older GitHub branch/folder
    for retired_name in ("vermicompost-warehouse.jpg", "vermicompost-warehouse.webp"):
        retired_file = dest_assets / "birat-biotech" / retired_name
        if retired_file.exists():
            retired_file.unlink()

    for folder_name in ("css", "js"):
        sub_src = SRC_DIR / folder_name
        if sub_src.exists() and any(sub_src.iterdir()):
            dest_sub = SITE_DIR / "assets" / folder_name
            dest_sub.mkdir(parents=True, exist_ok=True)
            for item in sub_src.glob(f"*.{folder_name}"):
                shutil.copy2(item, dest_sub / item.name)

    return {
        "css": sha256_short(SITE_DIR / "assets" / "css" / "styles.css"),
        "js": sha256_short(SITE_DIR / "assets" / "js" / "app.js"),
    }


def apply_asset_hashes(doc: str, hashes: dict) -> str:
    doc = doc.replace("{{ASSET_HASH_CSS}}", hashes["css"])
    doc = doc.replace("{{ASSET_HASH_JS}}", hashes["js"])
    doc = re.sub(
        r'(/assets/css/styles\.css)(?:\?v=[a-f0-9]+)?(?=["\'])',
        rf"\1?v={hashes['css']}",
        doc,
    )
    doc = re.sub(
        r'(/assets/js/app\.js)(?:\?v=[a-f0-9]+)?(?=["\'])',
        rf"\1?v={hashes['js']}",
        doc,
    )
    return doc


class SingleLanguageHTMLCompiler(html.parser.HTMLParser):
    """
    Balanced HTML AST filter:
    - Strips any subtree with data-i18n != target_lang (including nested <span> tags).
    - Unwraps outer <span data-i18n="{target_lang}" ...>...</span> so compiled DOM is 100% pure semantic HTML.
    - Preserves character entities, scripts, JSON-LD, and attributes byte-for-byte.
    """

    def __init__(self, target_lang: str):
        super().__init__(convert_charrefs=False)
        self.target_lang = target_lang
        self.skip_depth = 0
        self.open_stack: list[tuple[str, str]] = []
        self.out: list[str] = []

    def _trim_preceding_indent_line(self):
        if self.out:
            last = self.out[-1]
            # Remove trailing blank space on the current line right before a stripped [data-i18n] line
            cleaned = re.sub(r"\n[ \t]+$", "\n", last)
            self.out[-1] = cleaned

    def handle_decl(self, decl: str):
        if self.skip_depth == 0:
            self.out.append(f"<!{decl}>")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        is_void = tag.lower() in VOID_TAGS
        if self.skip_depth > 0:
            if not is_void:
                self.skip_depth += 1
            return

        attr_map = dict(attrs)
        i18n_lang = attr_map.get("data-i18n")
        if i18n_lang in ("en", "ne"):
            if i18n_lang != self.target_lang:
                self._trim_preceding_indent_line()
                if not is_void:
                    self.skip_depth = 1
                return
            if not is_void:
                self.open_stack.append((tag.lower(), "UNWRAP"))
            return

        if not is_void:
            self.open_stack.append((tag.lower(), "KEEP"))
        self.out.append(self.get_starttag_text())

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]):
        if self.skip_depth > 0:
            return
        attr_map = dict(attrs)
        i18n_lang = attr_map.get("data-i18n")
        if i18n_lang in ("en", "ne"):
            return
        self.out.append(self.get_starttag_text())

    def handle_endtag(self, tag: str):
        t_low = tag.lower()
        if t_low in VOID_TAGS:
            return
        if self.skip_depth > 0:
            self.skip_depth -= 1
            return

        for idx in range(len(self.open_stack) - 1, -1, -1):
            if self.open_stack[idx][0] == t_low:
                _, mode = self.open_stack.pop(idx)
                if mode == "KEEP":
                    self.out.append(f"</{tag}>")
                return
        self.out.append(f"</{tag}>")

    def handle_data(self, data: str):
        if self.skip_depth == 0:
            self.out.append(data)

    def handle_entityref(self, name: str):
        if self.skip_depth == 0:
            self.out.append(f"&{name};")

    def handle_charref(self, name: str):
        if self.skip_depth == 0:
            self.out.append(f"&#{name};")

    def handle_comment(self, data: str):
        if self.skip_depth == 0:
            self.out.append(f"<!--{data}-->")


def compile_single_language_dom(raw_html: str, lang: str) -> str:
    compiler = SingleLanguageHTMLCompiler(lang)
    compiler.feed(raw_html)
    compiler.close()
    compiled = "".join(compiler.out)
    # Collapse whitespace-only lines inside unwrapped headings/paragraphs/buttons cleanly
    compiled = re.sub(r"\n[ \t]*\n([ \t]*</(?:h[1-4]|p|a|strong|span|div|th|td|li)>)", r"\n\1", compiled)
    return compiled


def clean_plain_text(fragment: str) -> str:
    no_tags = TAG_STRIP_RE.sub("", fragment)
    return " ".join(html.unescape(no_tags).split())


def extract_visible_faqs(compiled_html: str) -> list[dict]:
    items = []
    for q_html, a_html in FAQ_ARTICLE_RE.findall(compiled_html):
        q_text = clean_plain_text(q_html)
        a_text = clean_plain_text(a_html)
        if q_text and a_text:
            items.append({
                "@type": "Question",
                "name": q_text,
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": a_text,
                },
            })
    return items


def localize_jsonld(
    doc: str,
    lang: str,
    domain: str,
    self_url: str,
    page_title_plain: str,
    page_desc_plain: str,
    active_nav: str,
    visible_faqs: list[dict],
) -> str:
    def _replace_ld(match: re.Match) -> str:
        open_tag, raw_json, close_tag = match.group(1), match.group(2), match.group(3)
        data = json.loads(raw_json)
        for node in data.get("@graph", []):
            if not isinstance(node, dict):
                continue
            ntype = node.get("@type")
            nid = str(node.get("@id", ""))

            # 1. Localize WebPage / CollectionPage / ContactPage (#webpage)
            if nid.endswith("/#webpage") or ntype in ("WebPage", "CollectionPage", "ContactPage"):
                node["@id"] = f"{self_url}#webpage"
                node["url"] = self_url
                node["name"] = page_title_plain
                node["description"] = page_desc_plain
                node["inLanguage"] = lang
                if "breadcrumb" in node:
                    node["breadcrumb"] = {"@id": f"{self_url}#breadcrumb"}
                if lang == "ne" and ntype == "CollectionPage" and isinstance(node.get("mainEntity"), dict):
                    me = node["mainEntity"]
                    me["name"] = "सजिलो ब्रान्ड अन्तर्गतका तीन स्वतन्त्र व्यवसायहरू"
                    ne_items = [
                        ("सजिलो बजार — कञ्चनबारी, विराटनगर-४ स्थित सुपरमार्केट", f"{domain}/ne/sajilobazar/"),
                        ("सजिलो बायो भेट — पशु औषधि, ग्रोवेल माछा दाना र गाई म्याट आयातकर्ता", f"{domain}/ne/sajilobiovet/"),
                        ("विराट बायो-टेक — ग्रामथान-१, मोरङमा ‘सजिलो मल’ १००% अर्गानिक गँड्यौला मल उत्पादक", f"{domain}/ne/biratbiotech/"),
                    ]
                    for li, (ne_name, ne_u) in zip(me.get("itemListElement", []), ne_items):
                        li["name"] = ne_name
                        li["url"] = ne_u
                elif lang == "ne" and ntype == "ContactPage" and isinstance(node.get("mainEntity"), dict):
                    node["mainEntity"]["name"] = "सजिलो अन्तर्गतका तीन स्वतन्त्र व्यवसायहरूको सम्पर्क निर्देशिका"

            # 2. Localize BreadcrumbList (#breadcrumb)
            elif nid.endswith("/#breadcrumb") or ntype == "BreadcrumbList":
                node["@id"] = f"{self_url}#breadcrumb"
                elems = node.get("itemListElement", [])
                if lang == "ne" and len(elems) >= 2:
                    elems[0]["name"] = "सजिलो (SAJILO)"
                    elems[0]["item"] = f"{domain}/ne/"
                    elems[1]["name"] = NEPALI_BREADCRUMB_NAMES.get(active_nav, elems[1].get("name", ""))
                    elems[1]["item"] = self_url

            # 3. Localize FAQPage (#faq) with 100% visible-DOM-matched single-language Q&As
            elif nid.endswith("/#faq") or ntype == "FAQPage":
                node["@id"] = f"{self_url}#faq"
                node["inLanguage"] = lang
                if visible_faqs:
                    node["mainEntity"] = visible_faqs

        formatted = json.dumps(data, ensure_ascii=False, indent=4)
        return f"{open_tag}\n  {formatted}\n  {close_tag}"

    return JSONLD_SCRIPT_RE.sub(_replace_ld, doc)


def render_page(
    page_file: Path,
    out_rel: str,
    lang: str,
    canonical_slug: str | None,
    active_nav: str,
    config_tokens: dict,
    partials: dict,
    hashes: dict,
) -> Path:
    domain = config_tokens["site.domain"]
    is_404 = canonical_slug is None
    doc = load_text(page_file)

    for p_name, p_content in partials.items():
        doc = doc.replace(f"{{{{PARTIAL:{p_name}}}}}", p_content)

    # Navigation active states
    for nk in NAV_KEYS:
        is_cur = nk == active_nav
        doc = doc.replace(f"{{{{NAV_{nk}_CLASS}}}}", "is-active" if is_cur else "")
        doc = doc.replace(f"{{{{NAV_{nk}_ARIA}}}}", 'aria-current="page"' if is_cur else "")

    # Language switcher links & active state
    en_switch_href = "/" if is_404 else canonical_slug
    ne_switch_href = "/ne/" if is_404 else f"/ne{canonical_slug}"
    doc = doc.replace("{{LANG_SWITCH_EN_HREF}}", en_switch_href)
    doc = doc.replace("{{LANG_SWITCH_NE_HREF}}", ne_switch_href)
    doc = doc.replace("{{LANG_EN_CLASS}}", "is-active" if lang == "en" else "")
    doc = doc.replace("{{LANG_NE_CLASS}}", "is-active" if lang == "ne" else "")
    doc = doc.replace("{{LANG_EN_ARIA}}", 'aria-current="true"' if lang == "en" else "")
    doc = doc.replace("{{LANG_NE_ARIA}}", 'aria-current="true"' if lang == "ne" else "")

    # Resolve shared root assets vs locale-scoped internal navigation routes
    doc = doc.replace("{{ASSET_ROOT}}", "")
    doc = doc.replace("{{ROOT}}/assets/", "/assets/")
    doc = doc.replace("{{ROOT}}/favicon.ico", "/favicon.ico")
    doc = doc.replace("{{ROOT}}/site.webmanifest", "/site.webmanifest")
    locale_prefix = "" if lang == "en" else "/ne"
    doc = doc.replace("{{ROOT}}/", f"{locale_prefix}/")

    for k, v in config_tokens.items():
        doc = doc.replace(f"{{{{CFG:{k}}}}}", v)

    doc = apply_asset_hashes(doc, hashes)

    # Extract bilingual title & description attributes from <body>, then clean <body>
    m_title = re.search(rf'data-title-{lang}="([^"]*)"', doc, re.DOTALL)
    m_desc = re.search(rf'data-desc-{lang}="([^"]*)"', doc, re.DOTALL)
    if not m_title or not m_desc:
        raise ValueError(f"[{page_file.name}] Missing data-title-{lang} or data-desc-{lang} on <body>")

    title_plain = html.unescape(m_title.group(1).strip())
    desc_plain = html.unescape(m_desc.group(1).strip())
    title_esc = html.escape(title_plain, quote=False)
    desc_esc = html.escape(desc_plain, quote=True)
    title_attr_esc = html.escape(title_plain, quote=True)

    # Clean <body ...> attributes
    doc = re.sub(r"<body\b[^>]*>", "<body>", doc, count=1, flags=re.DOTALL)

    # Set <html lang="{lang}" data-lang="{lang}" ...>
    doc = re.sub(
        r"<html\b[^>]*>",
        f'<html lang="{lang}" data-lang="{lang}" translate="no" class="notranslate">',
        doc,
        count=1,
    )

    # Strip internal HTML comments before single-language AST compilation
    doc = HTML_COMMENT_RE.sub("", doc)

    # Compile pure single-language DOM (strips other language & unwraps [data-i18n])
    doc = compile_single_language_dom(doc, lang)

    # Localize aria-labels on Nepali pages
    if lang == "ne":
        for en_label, ne_label in NEPALI_ARIA_LABELS.items():
            doc = doc.replace(f'aria-label="{en_label}"', f'aria-label="{ne_label}"')

    # Localize <title>, <meta name="description">, Open Graph & Twitter tags
    doc = TITLE_TAG_RE.sub(lambda _: f"<title>{title_esc}</title>", doc, count=1)
    doc = META_DESC_RE.sub(lambda _: f'<meta name="description" content="{desc_esc}">', doc, count=1)
    doc = re.sub(
        r'<meta\s+property="og:title"\s+content="[^"]*">',
        lambda _: f'<meta property="og:title" content="{title_attr_esc}">',
        doc,
        count=1,
    )
    doc = re.sub(
        r'<meta\s+property="og:description"\s+content="[^"]*">',
        lambda _: f'<meta property="og:description" content="{desc_esc}">',
        doc,
        count=1,
    )
    doc = re.sub(
        r'<meta\s+name="twitter:title"\s+content="[^"]*">',
        lambda _: f'<meta name="twitter:title" content="{title_attr_esc}">',
        doc,
        count=1,
    )
    doc = re.sub(
        r'<meta\s+name="twitter:description"\s+content="[^"]*">',
        lambda _: f'<meta name="twitter:description" content="{desc_esc}">',
        doc,
        count=1,
    )

    if lang == "ne":
        doc = doc.replace('<meta property="og:site_name" content="SAJILO">', '<meta property="og:site_name" content="सजिलो (SAJILO)">')
        doc = doc.replace('<meta property="og:locale" content="en_US">', '<meta property="og:locale" content="ne_NP">')
        doc = doc.replace('<meta property="og:locale:alternate" content="ne_NP">', '<meta property="og:locale:alternate" content="en_US">')
        ne_alt = html.escape(NEPALI_OG_IMAGE_ALTS.get(active_nav, NEPALI_OG_IMAGE_ALTS[""]), quote=True)
        doc = re.sub(r'<meta\s+property="og:image:alt"\s+content="[^"]*">', lambda _: f'<meta property="og:image:alt" content="{ne_alt}">', doc)
        doc = re.sub(r'<meta\s+name="twitter:image:alt"\s+content="[^"]*">', lambda _: f'<meta name="twitter:image:alt" content="{ne_alt}">', doc)

    if not is_404:
        en_url = f"{domain}{canonical_slug}"
        ne_url = f"{domain}/ne{canonical_slug}"
        self_url = en_url if lang == "en" else ne_url
        alt_href = ne_switch_href if lang == "en" else en_switch_href
        self_path = en_switch_href if lang == "en" else ne_switch_href

        # Replace canonical + hreflang block with full reciprocal 3-tag cluster (en, ne, x-default)
        hreflang_block = (
            f'<link rel="canonical" href="{self_url}">\n'
            f'  <link rel="alternate" hreflang="en" href="{en_url}">\n'
            f'  <link rel="alternate" hreflang="ne" href="{ne_url}">\n'
            f'  <link rel="alternate" hreflang="x-default" href="{en_url}">'
        )
        doc = re.sub(
            r'<link\s+rel="canonical"\s+href="[^"]*">(?:\s*<link\s+rel="alternate"\s+hreflang="[^"]*"\s+href="[^"]*">)*',
            lambda _: hreflang_block,
            doc,
            count=1,
        )
        doc = re.sub(
            r'<meta\s+property="og:url"\s+content="[^"]*">',
            lambda _: f'<meta property="og:url" content="{self_url}">',
            doc,
            count=1,
        )

        # Localize JSON-LD @graph (#webpage, #breadcrumb, #faq) while preserving canonical entity @ids
        visible_faqs = extract_visible_faqs(doc)
        doc = localize_jsonld(
            doc, lang, domain, self_url, title_plain, desc_plain, active_nav, visible_faqs
        )

        # Inject Chromium Speculation Rules API for instant 0ms language switch & route prefetch
        same_locale_paths = [
            (s if lang == "en" else f"/ne{s}")
            for s in CANONICAL_SLUGS
            if (s if lang == "en" else f"/ne{s}") != self_path
        ]
        speculation_obj = {
            "prerender": [
                {
                    "urls": [alt_href],
                    "eagerness": "moderate",
                }
            ],
            "prefetch": [
                {
                    "urls": same_locale_paths,
                    "eagerness": "moderate",
                }
            ],
        }
        spec_script = (
            '  <script type="speculationrules">\n  '
            + json.dumps(speculation_obj, ensure_ascii=False)
            + "\n  </script>\n</head>"
        )
        doc = doc.replace("</head>", spec_script, 1)

    # Tidy stray trailing spaces inside nav-link & lang-btn attributes when inactive
    doc = doc.replace('class="nav-link "', 'class="nav-link"')
    doc = doc.replace('class="lang-btn "', 'class="lang-btn"')
    doc = re.sub(r'(<a class="(?:nav-link|lang-btn)[^"]*"[^>]*?)\s+>', r"\1>", doc)

    out_path = SITE_DIR / out_rel
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


class HTMLAssetAuditParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.local_refs = []
        self.img_issues = []
        self.visible_texts = []
        self.in_script_style = 0
        self.in_body = False

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t == "body":
            self.in_body = True
        if t in ("script", "style"):
            self.in_script_style += 1

        attr_map = dict(attrs)
        for attr_name in ("href", "src"):
            val = attr_map.get(attr_name)
            if val:
                self.local_refs.append((t, attr_name, val))
        if "srcset" in attr_map and attr_map["srcset"]:
            for candidate in attr_map["srcset"].split(","):
                parts = candidate.strip().split()
                if parts:
                    self.local_refs.append((t, "srcset", parts[0]))
        if t == "img":
            src = attr_map.get("src", "<missing-src>")
            aria_hidden = attr_map.get("aria-hidden") == "true"
            if "alt" not in attr_map or (not aria_hidden and not attr_map.get("alt", "").strip()):
                self.img_issues.append(f"<img> missing non-empty alt ({src})")
            if not attr_map.get("width") or not attr_map.get("height"):
                self.img_issues.append(f"<img> missing width/height ({src})")

    def handle_endtag(self, tag):
        t = tag.lower()
        if t == "body":
            self.in_body = False
        if t in ("script", "style") and self.in_script_style > 0:
            self.in_script_style -= 1

    def handle_data(self, data):
        if self.in_body and self.in_script_style == 0:
            s = data.strip()
            if s:
                self.visible_texts.append(s)


def resolve_local_ref(html_file: Path, raw_url: str, domain: str) -> Path | None:
    url = raw_url.strip()
    if not url or url.startswith(("#", "tel:", "mailto:", "javascript:", "data:")):
        return None
    if url.startswith(("http://", "https://")):
        if domain and url.startswith(domain):
            url = url[len(domain):] or "/"
        else:
            return None
    clean_path = url.split("#", 1)[0].split("?", 1)[0]
    if not clean_path:
        return None
    if clean_path.startswith("/"):
        candidate = SITE_DIR / clean_path.lstrip("/")
    else:
        candidate = (html_file.parent / clean_path).resolve()
    if candidate.is_dir():
        candidate = candidate / "index.html"
    return candidate


def expected_route_metadata(rel: str, domain: str) -> tuple[str, bool, str | None, str | None]:
    """Returns (expected_lang, is_404, expected_en_url, expected_ne_url)."""
    is_ne = rel.startswith("ne/")
    lang = "ne" if is_ne else "en"
    if rel in ("404.html", "ne/404.html"):
        return lang, True, None, None
    sub = rel[3:] if is_ne else rel
    slug = "/" if sub == "index.html" else "/" + sub.removesuffix("index.html")
    return lang, False, f"{domain}{slug}", f"{domain}/ne{slug}"


def validate_site(domain: str) -> list[str]:
    errors: list[str] = []

    text_exts = {".html", ".xml", ".txt", ".webmanifest"}
    special_names = {"_headers", "_redirects", ".htaccess"}

    expected_html_files = {
        "index.html",
        "sajilobazar/index.html",
        "sajilobiovet/index.html",
        "biratbiotech/index.html",
        "contact/index.html",
        "404.html",
        "ne/index.html",
        "ne/sajilobazar/index.html",
        "ne/sajilobiovet/index.html",
        "ne/biratbiotech/index.html",
        "ne/contact/index.html",
        "ne/404.html",
    }
    for req_rel in sorted(expected_html_files):
        if not (SITE_DIR / req_rel).exists():
            errors.append(f"[{req_rel}] Missing compiled HTML route in /site")

    for fpath in sorted(SITE_DIR.rglob("*")):
        if not fpath.is_file():
            continue
        rel = str(fpath.relative_to(SITE_DIR))
        if fpath.suffix in text_exts or fpath.name in special_names:
            content = load_text(fpath)

            # 1. Unresolved template tokens
            unresolved = sorted(set(UNRESOLVED_TOKEN_RE.findall(content)))
            if unresolved:
                errors.append(f"[{rel}] Unresolved template token(s): {', '.join(unresolved)}")

            # 2. Hard-forbidden strings (including leaked data-i18n / data-title-* / data-desc-*)
            for bad_str, reason in HARD_FORBIDDEN_STRINGS:
                if bad_str in content:
                    errors.append(f"[{rel}] Forbidden content '{bad_str}' ({reason})")

            # 3. Hard-forbidden regex patterns
            if fpath.name != "llms.txt":
                for pat, reason in HARD_FORBIDDEN_PATTERNS:
                    matches = pat.findall(content)
                    if matches:
                        errors.append(f"[{rel}] {reason} ({len(matches)} hit(s))")

            # 4. HTML-specific Phase 3 + Phase 4 checks
            if fpath.suffix == ".html":
                exp_lang, is_404, exp_en_url, exp_ne_url = expected_route_metadata(rel, domain)
                exp_self_url = exp_en_url if exp_lang == "en" else exp_ne_url

                if f'<html lang="{exp_lang}" data-lang="{exp_lang}"' not in content:
                    errors.append(f"[{rel}] Missing <html lang=\"{exp_lang}\" data-lang=\"{exp_lang}\">")

                head_match = HEAD_RE.search(content)
                head_html = head_match.group(1) if head_match else ""

                if LIQUOR_AD_POLICY_RE.search(head_html):
                    errors.append(f"[{rel}] Restricted liquor/alcohol term found inside <head> / JSON-LD")
                if ">>" in head_html:
                    errors.append(f"[{rel}] Malformed double '>>' found inside <head>")

                # Title length <= 60 chars + Nepali Devanagari presence on /ne/
                t_match = TITLE_TAG_RE.search(head_html)
                if not t_match:
                    errors.append(f"[{rel}] Missing <title> tag")
                else:
                    t_val = html.unescape(t_match.group(1).strip())
                    if len(t_val) > 60 or len(t_val) < 20:
                        errors.append(f"[{rel}] <title> length {len(t_val)}c outside 20..60c: {t_val}")
                    if exp_lang == "ne" and not re.search(r"[\u0900-\u097F]", t_val):
                        errors.append(f"[{rel}] Nepali route <title> lacks Devanagari text: {t_val}")

                # Meta description length
                d_match = META_DESC_RE.search(head_html)
                if not d_match:
                    errors.append(f"[{rel}] Missing <meta name=\"description\">")
                elif not is_404:
                    d_val = html.unescape(d_match.group(1).strip())
                    min_desc = 115 if exp_lang == "en" else 105
                    if len(d_val) < min_desc or len(d_val) > 160:
                        errors.append(f"[{rel}] <meta description> outside {min_desc}..160c ({len(d_val)}c): {d_val}")
                    if exp_lang == "ne" and not re.search(r"[\u0900-\u097F]", d_val):
                        errors.append(f"[{rel}] Nepali route <meta description> lacks Devanagari text")

                # Canonical, reciprocal hreflang, Open Graph locale/url, Speculation Rules & JSON-LD language checks
                if not is_404:
                    c_match = CANONICAL_RE.search(head_html)
                    if not c_match or c_match.group(1) != exp_self_url:
                        errors.append(f"[{rel}] Canonical mismatch (expected {exp_self_url}, got {c_match.group(1) if c_match else None})")

                    hl_map = dict(HREFLANG_RE.findall(head_html))
                    expected_hl = {"en": exp_en_url, "ne": exp_ne_url, "x-default": exp_en_url}
                    if hl_map != expected_hl:
                        errors.append(f"[{rel}] Hreflang mismatch: got {hl_map}, expected {expected_hl}")

                    exp_og_locale = "en_US" if exp_lang == "en" else "ne_NP"
                    ogl_match = OG_LOCALE_RE.search(head_html)
                    if not ogl_match or ogl_match.group(1) != exp_og_locale:
                        errors.append(f"[{rel}] og:locale mismatch (expected {exp_og_locale})")

                    ogu_match = OG_URL_RE.search(head_html)
                    if not ogu_match or ogu_match.group(1) != exp_self_url:
                        errors.append(f"[{rel}] og:url mismatch (expected {exp_self_url})")

                    spec_blocks = SPECULATION_SCRIPT_RE.findall(head_html)
                    if len(spec_blocks) != 1:
                        errors.append(f"[{rel}] Expected 1 <script type=\"speculationrules\"> block, found {len(spec_blocks)}")
                    else:
                        try:
                            spec_json = json.loads(spec_blocks[0])
                            for rule_group in ("prerender", "prefetch"):
                                for entry in spec_json.get(rule_group, []):
                                    for u in entry.get("urls", []):
                                        t_file = resolve_local_ref(fpath, u, domain)
                                        if t_file is None or not t_file.exists():
                                            errors.append(f"[{rel}] Speculation rule URL does not exist: {u}")
                        except json.JSONDecodeError as exc:
                            errors.append(f"[{rel}] Invalid speculationrules JSON: {exc}")

                blocks = [m.group(2) for m in JSONLD_SCRIPT_RE.finditer(content)]
                for idx, raw_json in enumerate(blocks, 1):
                    try:
                        parsed_ld = json.loads(raw_json)
                        for node in parsed_ld.get("@graph", []):
                            if not isinstance(node, dict):
                                continue
                            nid = str(node.get("@id", ""))
                            if nid.endswith("/sajilobiovet/#business") and ("geo" in node or "hasMap" in node):
                                errors.append(f"[{rel}] sajilobiovet/#business must NOT include street geo/hasMap")
                            if nid.endswith("/#webpage") or nid.endswith("/#faq"):
                                if node.get("inLanguage") != exp_lang:
                                    errors.append(f"[{rel}] JSON-LD {nid} inLanguage={node.get('inLanguage')} != '{exp_lang}'")
                            if nid.endswith("/#faq") and exp_lang == "ne":
                                for q_node in node.get("mainEntity", []):
                                    if not re.search(r"[\u0900-\u097F]", q_node.get("name", "")):
                                        errors.append(f"[{rel}] Nepali FAQPage Question not localized to Devanagari")
                    except json.JSONDecodeError as exc:
                        errors.append(f"[{rel}] Invalid JSON-LD block #{idx}: {exc}")

                if "/assets/css/styles.css?v=" not in content:
                    errors.append(f"[{rel}] Missing cache-busted styles.css?v=<hash>")
                if "/assets/js/app.js?v=" not in content:
                    errors.append(f"[{rel}] Missing cache-busted app.js?v=<hash>")

                parser = HTMLAssetAuditParser()
                parser.feed(content)
                for issue in parser.img_issues:
                    errors.append(f"[{rel}] {issue}")
                for tag, attr_name, ref_val in parser.local_refs:
                    target = resolve_local_ref(fpath, ref_val, domain)
                    if target is not None and not target.exists():
                        errors.append(f"[{rel}] Broken local <{tag} {attr_name}=\"{ref_val}\"> -> {target}")

                # Single-language visible DOM purity check
                if exp_lang == "ne":
                    # Ensure zero unlocalized multi-word English prose sentences leaked onto /ne/
                    for txt in parser.visible_texts:
                        if (
                            not re.search(r"[\u0900-\u097F]", txt)
                            and len(re.findall(r"[A-Za-z]{3,}", txt)) >= 4
                            and "facebook.com/" not in txt
                        ):
                            errors.append(f"[{rel}] Unlocalized English text leaked onto Nepali page: '{txt[:80]}'")
                else:
                    # On English pages, Devanagari is allowed ONLY on the 'नेपाली' switch pill or parenthetical brand mentions
                    for txt in parser.visible_texts:
                        if re.search(r"[\u0900-\u097F]", txt):
                            if txt != "नेपाली" and not re.search(r"[A-Za-z]", txt):
                                errors.append(f"[{rel}] Pure Nepali text leaked onto English page: '{txt[:80]}'")

    # 5. Validate sitemap.xml XML well-formedness, 10 canonical locs, reciprocal xhtml:link hreflang & ad-safety
    sitemap_path = SITE_DIR / "sitemap.xml"
    if sitemap_path.exists():
        sm_text = load_text(sitemap_path)
        try:
            root = ET.fromstring(sm_text)
            ns = {
                "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
                "xhtml": "http://www.w3.org/1999/xhtml",
            }
            locs = []
            for url_el in root.findall("sm:url", ns):
                loc_el = url_el.find("sm:loc", ns)
                if loc_el is None or not loc_el.text:
                    errors.append("[sitemap.xml] <url> missing <loc>")
                    continue
                locs.append(loc_el.text.strip())
                hl_links = {
                    el.attrib.get("hreflang"): el.attrib.get("href")
                    for el in url_el.findall("xhtml:link", ns)
                    if el.attrib.get("rel") == "alternate"
                }
                if set(hl_links.keys()) != {"en", "ne", "x-default"}:
                    errors.append(f"[sitemap.xml] {loc_el.text} missing full en/ne/x-default xhtml:link cluster")
            expected_locs = {f"{domain}{s}" for s in CANONICAL_SLUGS} | {f"{domain}/ne{s}" for s in CANONICAL_SLUGS}
            if set(locs) != expected_locs:
                errors.append(f"[sitemap.xml] <loc> set mismatch: got {len(locs)} URLs, expected 10 canonical EN+NE URLs")
        except ET.ParseError as exc:
            errors.append(f"[sitemap.xml] XML parse error: {exc}")
        if LIQUOR_AD_POLICY_RE.search(sm_text):
            errors.append("[sitemap.xml] Restricted liquor/alcohol term found inside sitemap.xml")
    else:
        errors.append("[sitemap.xml] Missing from /site")

    if not (SITE_DIR / "llms.txt").exists():
        errors.append("[llms.txt] Missing from /site")

    # 6. Validate _headers & _redirects presence and Cloudflare header-merge safety
    for special in ("_headers", "_redirects"):
        sp = SITE_DIR / special
        if not sp.exists():
            errors.append(f"[{special}] Missing from /site")
        if (SITE_DIR / f"{special}.txt").exists():
            errors.append(f"[{special}.txt] Accidental .txt extension in /site")

    headers_text = load_text(SITE_DIR / "_headers")
    if re.search(r"^/\*\s*\n(?:[ \t]+.+\n)*?[ \t]+Content-Language:", headers_text, re.M):
        errors.append("[_headers] Do not set Content-Language under /* (Cloudflare Pages merges it onto /ne/*)")
    if re.search(r"^/ne/\*\s*$", headers_text, re.M):
        errors.append("[_headers] Scope /ne/ canonical routes explicitly instead of /ne/* so X-Robots-Tag never merges onto /ne/404.html")

    # 7. Phase 5 Asset, Responsive srcset, Mobile Dock & Lightbox checks
    for bad_asset in ("vermicompost-warehouse.jpg", "vermicompost-warehouse.webp"):
        if (SITE_DIR / "assets" / "birat-biotech" / bad_asset).exists():
            errors.append(f"[assets/birat-biotech/{bad_asset}] Discontinued Urvar Mato warehouse photo must not be shipped")

    logo_png = SITE_DIR / "assets" / "brand" / "sajilo-logo.png"
    logo_112 = SITE_DIR / "assets" / "brand" / "sajilo-logo-112.webp"
    if not logo_112.exists():
        errors.append("[assets/brand/sajilo-logo-112.webp] Missing 112w WebP header logo")
    if logo_png.exists() and logo_png.stat().st_size > 30720:
        errors.append(f"[assets/brand/sajilo-logo.png] Logo PNG exceeds 30 KB budget ({logo_png.stat().st_size} B)")

    for req_rel in sorted(expected_html_files):
        hp = SITE_DIR / req_rel
        if not hp.exists():
            continue
        htxt = load_text(hp)
        if 'id="photo-lightbox"' not in htxt:
            errors.append(f"[{req_rel}] Missing native <dialog id=\"photo-lightbox\">")
        hdr_m = re.search(r"<header\b.*?</header>", htxt, re.S)
        if hdr_m and 'fetchpriority="high"' in hdr_m.group(0):
            errors.append(f"[{req_rel}] Header logo must not carry competing fetchpriority=\"high\"")
        main_m = re.search(r"<main\b.*?</main>", htxt, re.S)
        if main_m:
            for pic_m in re.finditer(r"<picture\b.*?</picture>", main_m.group(0), re.S):
                pic_html = pic_m.group(0)
                if "w," not in pic_html or 'sizes="' not in pic_html:
                    errors.append(f"[{req_rel}] <picture> inside <main> missing multi-width srcset or sizes attribute")
        if any(slug in req_rel for slug in ("sajilobazar/", "sajilobiovet/", "biratbiotech/")):
            if 'class="mobile-action-dock"' not in htxt:
                errors.append(f"[{req_rel}] Business page missing <nav class=\"mobile-action-dock\">")
            if "sajilobiovet/" in req_rel:
                dock_m = re.search(r'<nav\s+class="mobile-action-dock".*?</nav>', htxt, re.S)
                if dock_m and "maps/dir" in dock_m.group(0):
                    errors.append(f"[{req_rel}] Service-area business Sajilo Bio Vet must not expose street GPS directions in mobile dock")

    return errors


def main():
    normalize_src_special_files()

    config = json.loads(load_text(SRC_DIR / "config.json"))
    config_tokens = flatten_config(config)
    raw_domain = config_tokens.get("site.domain", "").strip().rstrip("/")
    config_tokens["site.domain"] = raw_domain
    config_tokens["site.domain_host"] = re.sub(r"^https?://", "", raw_domain)
    build_date = datetime.date.today().isoformat()

    partials = {}
    partials_dir = SRC_DIR / "partials"
    if partials_dir.exists():
        for p in partials_dir.glob("*.html"):
            partials[p.stem] = load_text(p)

    hashes = clean_and_sync_assets()

    # (src_template, en_out_rel, ne_out_rel, canonical_slug_or_None_for_404, active_nav)
    route_specs = [
        ("home.html", "index.html", "ne/index.html", "/", "HOME"),
        ("sajilo-bazar.html", "sajilobazar/index.html", "ne/sajilobazar/index.html", "/sajilobazar/", "BAZAR"),
        ("sajilo-biovet.html", "sajilobiovet/index.html", "ne/sajilobiovet/index.html", "/sajilobiovet/", "BIOVET"),
        ("birat-biotech.html", "biratbiotech/index.html", "ne/biratbiotech/index.html", "/biratbiotech/", "BIOTECH"),
        ("contact.html", "contact/index.html", "ne/contact/index.html", "/contact/", "CONTACT"),
        ("404.html", "404.html", "ne/404.html", None, ""),
    ]

    built = []
    pages_dir = SRC_DIR / "pages"
    for src_name, en_out, ne_out, canonical_slug, active_nav in route_specs:
        src_path = pages_dir / src_name
        if src_path.exists():
            for lang, out_rel in (("en", en_out), ("ne", ne_out)):
                out_path = render_page(
                    src_path, out_rel, lang, canonical_slug, active_nav, config_tokens, partials, hashes
                )
                built.append(str(out_path.relative_to(SITE_DIR)))

    for seo_name in ("sitemap.xml", "robots.txt", "llms.txt", "site.webmanifest", "_headers", "_redirects", ".htaccess"):
        seo_src = SRC_DIR / seo_name
        if seo_src.exists():
            seo_text = load_text(seo_src)
            for k, v in config_tokens.items():
                seo_text = seo_text.replace(f"{{{{CFG:{k}}}}}", v)
            seo_text = seo_text.replace("{{BUILD_DATE}}", build_date)
            (SITE_DIR / seo_name).write_text(seo_text, encoding="utf-8")
            built.append(seo_name)

    errors = validate_site(raw_domain)

    print(
        f"Build complete! Generated {len(built)} route/SEO file(s) "
        f"[styles.css?v={hashes['css']}, app.js?v={hashes['js']}]: {', '.join(built)}"
    )

    if errors:
        print(f"\nBUILD VALIDATION FAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors:
            print(f"  ✗ {err}", file=sys.stderr)
        sys.exit(1)

    print("✓ All Phase 2–5 Single-Language Static Compilation, Hreflang, Schema, Responsive Srcset, UX & Asset checks passed with 0 errors!")


if __name__ == "__main__":
    main()
