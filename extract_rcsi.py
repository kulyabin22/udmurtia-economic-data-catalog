"""Отбор Удмуртии из ZIP РЦНИ без полной распаковки."""
import argparse
import csv
import io
import json
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_ZIP = Path.home() / "Desktop" / "BDMO_115_v2_27.01.22.zip"
SECTIONS = (
    "data_115_r1.csv",
    "data_115_r2.csv",
    "data_115_r8.csv",
    "data_115_r10.csv",
    "data_115_r11.csv",
    "data_115_r31_8312027.csv",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--sections", nargs="+", default=list(SECTIONS))
    parser.add_argument("--output", type=Path, default=ROOT / "rcsi_udmurtia.sqlite")
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Выходная база уже существует. Укажите другой путь через --output.")
    with zipfile.ZipFile(args.zip) as archive, closing(sqlite3.connect(args.output)) as db:
        db.execute("""CREATE TABLE observations (
            id INTEGER PRIMARY KEY, section TEXT, indicator_id TEXT,
            indicator TEXT, region TEXT, municipality TEXT, oktmo TEXT,
            year TEXT, value TEXT, unit TEXT, period TEXT, details_json TEXT
        )""")
        db.execute("CREATE TABLE sources (name TEXT, url TEXT, license TEXT)")
        db.execute("INSERT INTO sources VALUES (?,?,?)", (
            "РЦНИ / Росстат, БД ПМО 2006–2020, версия 2.0",
            "https://data.rcsi.science/data-catalog/datasets/115/", "CC BY-SA 4.0"))
        for section in args.sections:
            name = "data_115/" + section
            count = 0
            batch = []
            with archive.open(name) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, delimiter=";")
                if not reader.fieldnames or "region" not in reader.fieldnames:
                    raise ValueError(f"Нет поля region в {section}")
                for row in reader:
                    if row["region"].strip().casefold() != "удмуртская республика":
                        continue
                    batch.append((section, row.get("id_rosstat"), row.get("indicator"),
                        row.get("region"), row.get("municipality"), row.get("oktmo"),
                        row.get("year"), row.get("value"), row.get("unit"), row.get("period"),
                        json.dumps(row, ensure_ascii=False)))
                    count += 1
                    if len(batch) >= 5000:
                        db.executemany("INSERT INTO observations VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?)", batch)
                        batch.clear()
                if batch:
                    db.executemany("INSERT INTO observations VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?)", batch)
            db.commit()
            print(section, count, flush=True)
        db.execute("CREATE INDEX idx_region_year ON observations(oktmo, year)")
        db.execute("CREATE INDEX idx_indicator ON observations(indicator_id)")
        db.commit()
    print("Готово", args.output)


if __name__ == "__main__":
    main()
