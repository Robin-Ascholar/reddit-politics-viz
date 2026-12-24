"""Conservative, explicit rules for model inputs; canonical observations stay intact."""

from html.parser import HTMLParser
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from .common import fingerprint

PROFILES = {"lenient": (20, 100000), "recommended": (50, 100000), "strict": (100, 10000)}
HARD_NOISE = {"unexpanded_search_template", "error_page_only", "url_only", "severe_encoding_corruption"}
INLINE_HTML = re.compile(r"</?(?:a|span|strong|em|b|i|table|td|tr|h[1-6]|ul|ol|li|pre|code)\b[^>]*>", re.I)
BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "article", "section", "table", "tr", "td", "th", "pre", *[f"h{i}" for i in range(1, 7)]}
ERROR_ONLY = re.compile(r"(?:403\s+Forbidden|404\s+Not\s+Found|Access\s+Denied|Page\s+Not\s+Found|Service\s+Unavailable|(?:502\s+)?Bad\s+Gateway)[\s.!:\-]*", re.I)
FOOTER = re.compile(r"\s*(?:By signing up you agree to our Terms of Use and Privacy Policy|This site is protected by reCAPTCHA and the Google Privacy Policy and Terms of Service apply)[.!]?\s*$", re.I)
WIDGET_RULES = {
    "wordpress_login": ("Fill in your details below or click an icon to log in:",
                        ["You are commenting using your Google account.", "You are commenting using your Twitter account.", "Notify me of new"]),
    "insticator_comments": ("New Commenting System", ["Our comments are now powered by Insticator.", "We welcome relevant, respectful comments."]),
}


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        elif tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def model_text(text):
    if not INLINE_HTML.search(text):
        return text, False
    parser = VisibleText()
    parser.feed(text)
    parser.close()
    cleaned = " ".join("".join(parser.parts).split())
    return cleaned, cleaned != text


def prepare_model_text(text, text_kind=None):
    cleaned, changed = model_text(text)
    flags = []
    if changed:
        flags.append("residual_html_fixed")
    if any(marker in cleaned for marker in ["Ã", "Â", "â", "ð"]):
        from ftfy import fix_encoding
        fixed = fix_encoding(cleaned, restore_byte_a0=False, replace_lossy_sequences=False, decode_inconsistent_utf8=False)
        if fixed != cleaned:
            cleaned = fixed
            flags.append("mojibake_repaired")
    if text_kind == "external_news_article":
        for _, (marker, confirmations) in WIDGET_RULES.items():
            position = cleaned.find(marker)
            if position >= 0 and all(value in cleaned[position:] for value in confirmations):
                cleaned = cleaned[:position].rstrip()
                flags.append("known_comment_widget_removed")
                break
    # Only exact, anchored website footers; do not cut generic subscribe/privacy mentions.
    footer = FOOTER.search(cleaned) if text_kind == "external_news_article" else None
    if footer and len(cleaned[:footer.start()].split()) >= 50:
        cleaned = cleaned[:footer.start()].rstrip()
        flags.append("known_footer_removed")
    return " ".join(cleaned.split()), flags


def inspect_text(text, text_kind, original_eligible=True):
    cleaned, flags = prepare_model_text(text, text_kind)
    if re.search(r"(?:Â(?=[\s©®°])|â(?=[\s€])|Ã(?=[\x80-\xbf]))", cleaned):
        flags.append("suspected_mojibake")
    changed = cleaned != text
    words = len(cleaned.split())
    if words <= 100 and cleaned.startswith("Results for {phrase}") and all(
            token in cleaned for token in ["{results_count}", "{results_count_total}"]):
        flags.append("unexpanded_search_template")
    if ERROR_ONLY.fullmatch(cleaned):
        flags.append("error_page_only")
    if re.fullmatch(r"https?://\S+(?:\s+https?://\S+)*", cleaned, re.I):
        flags.append("url_only")
    if "\ufffd" in cleaned:
        flags.append("unicode_replacement_character")
    # Bound diagnostics on massive archive pages; this is a warning, not a language detector.
    probe = cleaned if len(cleaned) <= 64000 else cleaned[:32000] + " " + cleaned[-32000:]
    characters = [char for char in probe if not char.isspace()]
    letter_ratio = sum(char.isalpha() for char in characters) / len(characters) if characters else 0.0
    replacement_ratio = probe.count("\ufffd") / len(probe) if probe else 0.0
    if replacement_ratio >= .02 and letter_ratio < .6:
        flags.append("severe_encoding_corruption")
    if cleaned and letter_ratio < .5:
        flags.append("low_letter_ratio")
    tokens = probe.casefold().split()
    ngrams = [tuple(tokens[i:i + 5]) for i in range(max(0, len(tokens) - 4))]
    repetition = 1 - len(set(ngrams)) / len(ngrams) if ngrams else 0.0
    if words >= 2000 and repetition >= .85:
        flags.append("high_sampled_repetition")
    reasons, eligible = {}, {}
    article = text_kind == "external_news_article"
    for profile, (minimum, maximum) in PROFILES.items():
        minimum = minimum if article else (3 if profile == "strict" else 1)
        rejected = sorted(HARD_NOISE.intersection(flags))
        if not original_eligible:
            rejected.append("canonical_text_ineligible")
        if words < minimum:
            rejected.append("below_profile_min_words")
        if words > maximum:
            rejected.append("above_profile_max_words")
        if profile in {"recommended", "strict"} and "high_sampled_repetition" in flags:
            rejected.append("high_sampled_repetition")
        reasons[profile] = sorted(set(rejected))
        eligible[profile] = not rejected
    return cleaned, dict(word_count=words, text_changed=changed, quality_flags=sorted(flags),
                         letter_ratio=letter_ratio, repetition_ratio=repetition,
                         eligibility=eligible, reasons=reasons)


def canonical_url(value):
    if not isinstance(value, str) or not value.strip():
        return None, None
    try:
        parts = urlsplit(value.strip())
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            return None, None
        host = parts.hostname.lower().encode("idna").decode("ascii")
        if host.startswith("www."):
            host = host[4:]
        port = parts.port
        if port and (parts.scheme.lower(), port) not in {("http", 80), ("https", 443)}:
            host += f":{port}"
        query = [(key, val) for key, val in parse_qsl(parts.query, keep_blank_values=True)
                 if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}]
        # Retain case-sensitive paths and article-identifying query arguments.
        return host, host + (parts.path or "/") + ("?" + urlencode(sorted(query)) if query else "")
    except (ValueError, UnicodeError):
        return None, None


class Groups:
    """Union by lexical minimum makes snapshot grouping independent of row order."""
    def __init__(self):
        self.parents = {}

    def find(self, key):
        self.parents.setdefault(key, key)
        parent = key
        while self.parents[parent] != parent:
            parent = self.parents[parent]
        while self.parents[key] != key:
            previous = self.parents[key]
            self.parents[key] = parent
            key = previous
        return parent

    def union(self, first, second):
        first, second = self.find(first), self.find(second)
        self.parents[max(first, second)] = min(first, second)


def split_for(group, seed=42):
    number = int(fingerprint(seed, group), 16) % 100
    return "train" if number < 80 else "validation" if number < 90 else "test"


def chunks(text, size=384, overlap=48):
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("Require chunk size >= 1 and 0 <= overlap < size")
    words = text.split()
    start, previous_end, index = 0, 0, 0
    while start < len(words):
        end = min(start + size, len(words))
        yield dict(chunk_index=index, start_word=start, end_word=end, word_count=end - start,
                   new_words=end - previous_end, text=" ".join(words[start:end]))
        if end == len(words):
            break
        previous_end, start, index = end, end - overlap, index + 1
