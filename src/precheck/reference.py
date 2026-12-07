"""Normalization reference tables shared by every stage (no imports from other modules)."""
from __future__ import annotations

import math

# country code -> language code used in keyword lists
COUNTRY_TO_LANG = {
    "us": "en", "uk": "en", "kr": "ko", "jp": "ja", "de": "de", "ch": "de_ch",
    "fr": "fr", "es": "es", "mx": "es_mx", "br": "pt_br",
}

# product line (as exported) -> company label used in keyword lists
COMPANY_BY_PRODUCT_LINE = {
    "Nova Fold": "Nova",
    "Nova Buds": "Nova",
    "Orbit Flip": "Orbit",
    "Orbit Pods": "Orbit",
}

# header tokens -> canonical company label
COMPANY_ALIASES = {"nova": "Nova", "orbit": "Orbit"}

# header spelling variants -> canonical language code (longest tokens are matched first)
LANG_TOKEN_ALIASES = {
    "jp": "ja", "es(mx)": "es_mx", "esmx": "es_mx", "es-mx": "es_mx",
    "pt(br)": "pt_br", "de(ch)": "de_ch", "de-ch": "de_ch",
}
KNOWN_LANGS = set(COUNTRY_TO_LANG.values())


class KeywordListMismatchError(RuntimeError):
    """Raised by the validation gate. The pipeline stops; nothing downstream runs."""


def clean_text(value) -> str:
    """Strip NBSP and surrounding whitespace; NaN/None become ''."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).replace(" ", " ").strip()


def normalize_language(token: str) -> str | None:
    t = clean_text(token).lower().replace(" ", "")
    t = LANG_TOKEN_ALIASES.get(t, t).replace("-", "_")
    return t if t in KNOWN_LANGS else None
