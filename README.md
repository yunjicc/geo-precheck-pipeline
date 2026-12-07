# GEO Monitoring Pre-checks — 100% Keyword-List Validation · YouTube Channel Mapping

> **Built gates that run before the main processing: the keyword list must match the collected data 100%, and every cited YouTube link must resolve to a channel.**
> If either fails, the run stops and writes a report people can fix from. A new comparison table needs only two config values.

`Python` `pandas` `BigQuery` `SQL` · Sep 2026 – Present · [한국어](README.ko.md)

---

## 1. Background and problem

The core GEO metric is "share of keywords where the brand is mentioned", so the **keyword list is the denominator**. If it is wrong, every metric for that market is wrong.

- The list is maintained by hand in a spreadsheet: typos, missing rows and inconsistent headers (`Nova EN`, `NOVA_jp`, `orbit-KO`)
- Mismatches between the list and the collected data are **invisible in aggregate dashboards**. Counts per market can match while the keywords differ.
- Comparison tables differ by source (`query` vs `prompt_text`, `country_code` vs `mkt`), so every new table meant code changes
- Channel-level metrics need every cited YouTube link mapped to a channel, and gaps used to surface only after the main processing

## 2. Flow

```mermaid
flowchart TD
    A["Keyword list spreadsheet<br/>hand-typed headers"] --> B["Parse headers<br/>company · language tokens"]
    B --> C["Long format<br/>(company, language, keyword)<br/>+ Swiss rule"]
    D[("Collected data table<br/>unfamiliar column names")] --> E["Schema auto-detection<br/>names first, then values"]
    E --> F["Extract comparison keys"]
    C --> G{"Key-level, two-way compare<br/>100% match?"}
    F --> G
    G -- mismatch --> X["Stop<br/>mismatch report"]
    G -- match --> H["Normalize YouTube links<br/>watch · youtu.be · shorts · @handle"]
    H --> I["Look up mapping table<br/>→ auto-resolve the rest from public pages"]
    I --> J{"Every link<br/>has a channel?"}
    J -- gaps --> Y["Stop<br/>review sheet"]
    J -- complete --> Z["Start main processing"]
```

Its input is the table produced by the [weekly ingestion](https://github.com/yunjicc/geo-weekly-ingestion).

## 3. Design decisions

**① Compare keys, not counts, in both directions**
The gate compares on (company, language, keyword) and catches keywords that exist **only in the list and only in the data**. Any difference stops the run.
The first version only blocked keywords missing from the data; I changed it to two-way after confirming that data-only keywords also change the denominator.

**② Detect schema by name, then by value, and stop when ambiguous**
Date, filter, keyword and language columns are found by name hints first; if that is not decisive, by which column actually contains the expected values.
If there is not exactly one candidate, it **does not guess** and stops with the reason. Results are cached per table.
Comma-separated list columns (e.g. brands mentioned) are excluded from filter candidates even if they happen to contain the value. This exact mistake happened once.

**③ Accept hand-typed headers as they are**
Headers are parsed into a company token and a language token; spelling variants (`jp`→`ja`, `es(mx)`→`es_mx`) live in reference tables.
Markets that use German prompts, such as Switzerland, copy the German keywords when no Swiss column exists, and use the Swiss column when it does.

**④ Check YouTube mapping before the expensive step**
Links are normalized and matched against a mapping table; remaining video links are resolved automatically from the public watch page.
Anything still unresolved, or unsupported shapes such as playlists, produce a review sheet and stop the run.

**⑤ Skip finished stages, but re-run when inputs change**
Checkpoints store a hash of config values plus input file size and modification time. Overwriting the spreadsheet at the same path re-runs automatically.

## 4. Results

- New comparison tables work without code changes, with two config values (table, filter value)
- In one weekly run, ~13,700 unique YouTube links were checked and only **49** that auto-resolution could not fill went to manual review
- In the same run, 1,747 newly seen channels were screened and 36 official-account candidates were flagged for review
- Used in weekly monitoring for several product lines: foldable phones, earbuds, tablets, watches

## 5. How I used AI

- **Me**: traced the logic in existing notebooks and wrote **two design specs** defining inputs, outputs, reference tables, exception rules and stop conditions for each step; kept the specs updated where the implementation diverged
- **AI coding tools**: implementation from the specs, refactoring into 4 packages, review spreadsheets
- **Verification**: regression outputs on the same inputs after every change; edge cases (ambiguous filter column, per-platform duplicate counting, header boundary detection) found and fixed by me

## 6. Run it

This repository is a **sanitized re-implementation** of production code that runs locally. SQLite stands in for BigQuery; brands, products and channels are fictional.
The sample comparison table deliberately uses unfamiliar column names (`snapshot`, `prompt_text`, `mkt`, `link`).

```bash
pip install -r requirements.txt
python -m pytest -q                       # 26 tests
python run_demo.py                        # both gates pass
python run_demo.py --scenario mismatch    # one keyword edited by hand → validation gate stops
python run_demo.py --scenario yt          # one video without a channel → pre-check stops
```

```
 1. Validation gate (keyword list vs collected data)
  detected columns: {'date_col': 'snapshot', 'filter_col': 'product_line',
                     'keyword_col': 'prompt_text', 'language_col': 'mkt', 'language_from_country': True}

STOPPED: KeywordListMismatchError
2 keyword(s) differ — see output/KeywordMismatch_foldables_20261011.csv
side
only in collected data    1
only in keyword list      1

counts by market:                 ← counts match on both sides; the key-level compare still catches it
src                    data  list
Orbit   ko                3     3
```

| File | Role |
|---|---|
| `src/precheck/keyword_list.py` | Header parsing, long format, Swiss rule |
| `src/precheck/schema_detect.py` | Column auto-detection and cache |
| `src/precheck/validate.py` | 100% match validation gate |
| `src/precheck/yt_precheck.py` | YouTube link normalization, channel mapping, resolver hook |
| `src/precheck/checkpoint.py` | Checkpoints that notice changed inputs |
| `src/precheck/reference.py` | Country, language and company reference tables |
| `src/precheck/pipeline.py` | Run order |
