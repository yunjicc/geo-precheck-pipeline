"""Generate fictional inputs for the pre-check pipeline.

    python sample_data/generate.py

  collected.csv               the comparison table, with column names this code has never seen
  keyword_list.csv            wide sheet with hand-typed headers
  keyword_list_typo.csv       same sheet, one keyword edited by hand
  yt_mapping.csv              video id -> channel
  yt_mapping_incomplete.csv   one video missing
"""
import csv
import random
from pathlib import Path

HERE = Path(__file__).parent
DATE = "2026-10-11"
KEYWORDS = {
    "en": ["best foldable phone", "foldable phone battery life", "thinnest foldable 2026"],
    "ko": ["가장 좋은 폴더블폰", "폴더블폰 배터리", "가장 얇은 폴더블 2026"],
    "de": ["bestes faltbares handy", "faltbares handy akku", "dünnstes faltbares 2026"],
}
COUNTRY_LANG = {"us": "en", "kr": "ko", "de": "de", "ch": "de"}     # Swiss market: German prompts
PRODUCTS = ["Nova Fold", "Orbit Flip"]
VIDEOS = {"vid_nova_01": "@NovaOfficial", "vid_tech_02": "@TechReviewHub", "vid_tech_03": "@GadgetLab"}
LINKS = [f"https://www.youtube.com/watch?v={v}&t=12" for v in VIDEOS] + [
    "https://youtu.be/vid_tech_02?si=abc", "https://www.youtube.com/@GadgetLab/videos",
    "https://techsite.example/review", None]


def main():
    rnd = random.Random(3)
    # deliberately unfamiliar names: snapshot, product_line, prompt_text, mkt, link, brands
    header = ["snapshot", "product_line", "prompt_text", "prompt_type", "mkt", "engine", "link", "brands"]
    rows = []
    for product in PRODUCTS:
        for cc, lang in COUNTRY_LANG.items():
            for kw in KEYWORDS[lang]:
                for engine in ["Chatbot A", "Search Mode"]:          # same prompt per engine -> duplicates
                    rows.append([DATE, product, kw, "generic", cc, engine, rnd.choice(LINKS), "Nova, Orbit"])
    write(HERE / "collected.csv", header, rows)

    kl_header = ["No", "Category", "Nova EN", "NOVA_ko", "nova de", "Orbit EN", "orbit-KO", "Orbit DE"]
    kl = [[i + 1, "generic", KEYWORDS["en"][i], KEYWORDS["ko"][i], KEYWORDS["de"][i],
           KEYWORDS["en"][i], KEYWORDS["ko"][i], KEYWORDS["de"][i]] for i in range(3)]
    write(HERE / "keyword_list.csv", kl_header, kl)
    typo = [r[:] for r in kl]
    typo[1][6] = "폴더블 배터리"
    write(HERE / "keyword_list_typo.csv", kl_header, typo)

    mapping = [["video", v, ch] for v, ch in VIDEOS.items()]
    write(HERE / "yt_mapping.csv", ["key_type", "key", "channel"], mapping)
    write(HERE / "yt_mapping_incomplete.csv", ["key_type", "key", "channel"], mapping[1:])
    print(f"sample inputs written under {HERE}")


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


if __name__ == "__main__":
    main()
