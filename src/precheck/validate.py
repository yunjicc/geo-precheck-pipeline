"""Stage 1 — validation gate: the keyword list and the loaded data must match 100%.

Every visibility metric downstream is "share of keywords where the brand appears".
If one keyword is missing or misspelled on either side, the denominator is wrong for that
market, and nobody notices in an aggregate dashboard. So the gate compares on
(company, language_code, keyword) and **stops the pipeline** on any difference in
either direction, writing a report people can fix from.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from .reference import COMPANY_BY_PRODUCT_LINE, COUNTRY_TO_LANG, KeywordListMismatchError, clean_text

KEY = ["company", "language_code", "keyword"]


def load_collected(con: sqlite3.Connection, table: str, schema: dict, date_value: str,
                   product_lines: list[str]) -> pd.DataFrame:
    s = schema
    q = ",".join("?" for _ in product_lines)
    df = pd.read_sql_query(
        f'SELECT DISTINCT "{s["filter_col"]}" AS product_line, "{s["language_col"]}" AS lang_raw, '
        f'"{s["keyword_col"]}" AS keyword FROM "{table}" '
        f'WHERE "{s["date_col"]}" = ? AND "{s["filter_col"]}" IN ({q})',
        con, params=[date_value, *product_lines])
    df["company"] = df.product_line.map(COMPANY_BY_PRODUCT_LINE).fillna("Other")
    raw = df.lang_raw.str.lower()
    df["language_code"] = raw.map(COUNTRY_TO_LANG) if s["language_from_country"] else raw
    df["keyword"] = df.keyword.map(clean_text)
    return df[KEY].drop_duplicates()


def compare(keyword_list: pd.DataFrame, collected: pd.DataFrame) -> pd.DataFrame:
    """Rows present on only one side. Keys are compared case-insensitively."""
    kl = keyword_list[KEY].assign(_k=lambda d: d.keyword.str.lower())
    bl = collected[KEY].assign(_k=lambda d: d.keyword.str.lower())
    m = kl.merge(bl, on=["company", "language_code", "_k"], how="outer",
                 suffixes=("_list", "_data"), indicator=True)
    diff = m[m["_merge"] != "both"].copy()
    diff["side"] = diff["_merge"].map({"left_only": "only in keyword list",
                                       "right_only": "only in collected data"})
    diff["keyword"] = diff.keyword_list.fillna(diff.keyword_data)
    return diff[["side", *KEY]].sort_values(["side", "company", "language_code", "keyword"]).reset_index(drop=True)


def gate(keyword_list: pd.DataFrame, collected: pd.DataFrame, report_path: Path) -> None:
    diff = compare(keyword_list, collected)
    summary = (pd.concat([keyword_list.assign(src="list"), collected.assign(src="data")])
               .groupby(["company", "language_code", "src"]).size().unstack(fill_value=0))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    diff.to_csv(report_path, index=False, encoding="utf-8-sig")
    if not diff.empty:
        raise KeywordListMismatchError(
            f"{len(diff)} keyword(s) differ — see {report_path}\n"
            f"{diff.groupby('side').size().to_string()}\n\ncounts by market:\n{summary.to_string()}")
