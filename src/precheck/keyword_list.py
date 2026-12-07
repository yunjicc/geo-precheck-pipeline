"""Keyword list (wide sheet written by people) -> long format (company, language_code, keyword).

Headers are hand-typed and inconsistent: "Nova EN", "NOVA_jp", "Orbit es(mx)", "orbit-ko".
Each header is split into tokens; a column is a keyword column when it carries exactly one
company token and one language token. Everything else (No., Category, notes) is an id column.
"""
from __future__ import annotations

import re

import pandas as pd

from .reference import COMPANY_ALIASES, clean_text, normalize_language

def parse_header(header: str) -> tuple[str, str] | None:
    """'NOVA_es(mx)' -> ('Nova', 'es_mx'); 'Category' -> None."""
    h = clean_text(header).lower()
    companies = set()
    for alias, canon in COMPANY_ALIASES.items():
        if re.search(rf"(?<![a-z]){alias}(?![a-z])", h):
            companies.add(canon)
            h = re.sub(rf"(?<![a-z]){alias}(?![a-z])", " ", h)
    tokens = [t.strip("_-") for t in re.split(r"[\s/]+", h) if t.strip("_-")]
    langs = {lang for t in tokens if (lang := normalize_language(t))}
    if len(companies) == 1 and len(langs) == 1:
        return companies.pop(), langs.pop()
    return None


def to_long(df_wide: pd.DataFrame, swiss_from_german: bool = True) -> pd.DataFrame:
    """Melt keyword columns into rows. Swiss rule: when no de_ch column exists for a company,
    its German keywords are copied as de_ch (the Swiss market is monitored with German prompts)."""
    pairs = {c: parse_header(c) for c in df_wide.columns}
    kw_cols = {c: p for c, p in pairs.items() if p}
    if not kw_cols:
        raise ValueError("no keyword columns recognised in the header row")
    rows = []
    for col, (company, lang) in kw_cols.items():
        for v in df_wide[col]:
            kw = clean_text(v)
            if kw:
                rows.append((company, lang, kw))
    out = pd.DataFrame(rows, columns=["company", "language_code", "keyword"])
    if swiss_from_german:
        have = set(zip(out.company, out.language_code))
        for company in out.company.unique():
            if (company, "de") in have and (company, "de_ch") not in have:
                ch = out[(out.company == company) & (out.language_code == "de")].assign(language_code="de_ch")
                out = pd.concat([out, ch], ignore_index=True)
    return out.drop_duplicates().reset_index(drop=True)
