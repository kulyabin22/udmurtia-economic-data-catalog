"""Готовит таблицы и диаграмму по данным РЦНИ."""
import csv
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results_rcsi"
YEAR = "2019"
LABELS = {
    "stores": "Магазины — всего",
    "restaurants": "Рестораны, кафе, бары",
    "services": "Объекты бытового обслуживания",
    "investment": "Инвестиции организаций без малого бизнеса, тыс. руб.",
    "budget": "Доходы местного бюджета, тыс. руб.",
}


def select_metric(row, details):
    ident = row["indicator_id"]
    if ident == "8002001":
        return {"Магазины — всего": "stores",
                "Рестораны, кафе, бары": "restaurants"}.get(details.get("obroz"))
    if ident == "8401101" and details.get("okpd2") == row["indicator"]:
        return "services"
    if ident == "8109001":
        return "investment"
    if ident == "8013001" and details.get("stdohod") == "Всего":
        return "budget"
    return None


def main():
    OUT.mkdir(exist_ok=True)
    values = defaultdict(list)
    names = {}
    with closing(sqlite3.connect((ROOT / "rcsi_udmurtia.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""SELECT * FROM observations WHERE year=?
            AND indicator_id IN ('8002001','8401101','8109001','8013001')""", (YEAR,))
        for row in rows:
            details = json.loads(row["details_json"])
            if details.get("mun_level") != "1" or details.get("mun_type") not in ("7", "10"):
                continue
            metric = select_metric(row, details)
            if not metric or not row["oktmo"]:
                continue
            key = row["oktmo"]
            names[key] = row["municipality"]
            try:
                value = float(row["value"])
            except (TypeError, ValueError):
                continue
            values[key, metric].append(value)
    output = []
    for code, name in sorted(names.items(), key=lambda item: item[1]):
        record = {"oktmo": code, "municipality": name, "year": YEAR}
        for metric in LABELS:
            candidates = values.get((code, metric), [])
            # Не складываем неоднозначные записи.
            record[metric] = candidates[0] if len(candidates) == 1 else ""
        output.append(record)
    if not output:
        raise SystemExit("Нет подходящих строк")
    with (OUT / "municipalities_2019.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["oktmo", "municipality", "year", *LABELS], delimiter=";")
        writer.writeheader()
        writer.writerows(output)
    with (OUT / "indicators.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(["field", "description"])
        writer.writerows(LABELS.items())
    chart_rows = sorted((r for r in output if r["stores"] != ""), key=lambda r: r["stores"], reverse=True)
    width, height = 1000, 65 + 25 * len(chart_rows)
    scale = 520 / max((r["stores"] for r in chart_rows), default=1) if chart_rows else 1
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="20" y="30" font-size="21" font-family="Arial">Магазины по муниципалитетам, 2019</text>']
    for i, row in enumerate(chart_rows):
        y = 52 + i * 25
        bar = row["stores"] * scale
        svg.append(f'<text x="340" y="{y+14}" text-anchor="end" font-family="Arial" font-size="13">{escape(str(row["municipality"]))}</text>')
        svg.append(f'<rect x="355" y="{y}" width="{bar:.1f}" height="17" fill="#287c9e"/>')
        svg.append(f'<text x="{362+bar:.1f}" y="{y+14}" font-family="Arial" font-size="13">{row["stores"]:g}</text>')
    svg.append("</svg>")
    (OUT / "stores_2019.svg").write_text("\n".join(svg), encoding="utf-8")
    for metric in ("restaurants", "services", "investment", "budget"):
        ranked = sorted((r for r in output if r[metric] != ""), key=lambda r: r[metric], reverse=True)
        maximum = max((r[metric] for r in ranked), default=0) or 1
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{65 + 25 * len(ranked)}">',
                 '<rect width="100%" height="100%" fill="white"/>',
                 f'<text x="20" y="30" font-size="21" font-family="Arial">{escape(LABELS[metric])}, 2019</text>']
        for i, row in enumerate(ranked):
            y = 52 + i * 25
            bar = row[metric] * 520 / maximum
            parts.append(f'<text x="340" y="{y+14}" text-anchor="end" font-family="Arial" font-size="13">{escape(str(row["municipality"]))}</text>')
            parts.append(f'<rect x="355" y="{y}" width="{bar:.1f}" height="17" fill="#287c9e"/>')
            parts.append(f'<text x="{362+bar:.1f}" y="{y+14}" font-family="Arial" font-size="13">{row[metric]:g}</text>')
        parts.append("</svg>")
        (OUT / f"{metric}_2019.svg").write_text("\n".join(parts), encoding="utf-8")
    coverage = {label: sum(r[key] != "" for r in output) for key, label in LABELS.items()}
    duplicates = sum(len(v) > 1 for v in values.values())
    lines = ["# Экономическая активность муниципалитетов Удмуртии", "",
             "Цель — собрать сопоставимые показатели за 2019 год по городским округам и муниципальным районам.", "",
             f"В таблице территорий — {len(output)}. Для каждого показателя число заполненных значений следующее.", ""]
    lines += [f"- {label} — {n}" for label, n in coverage.items()]
    lines += ["", f"Неоднозначных сочетаний территории и показателя — {duplicates}. Они оставлены пустыми вместе с отсутствующими значениями.",
              "", "## Ограничения", "",
              "Данные исторические. ОКТМО и границы относятся к периоду наблюдения. Показатель инвестиций не охватывает малые предприятия. Денежные значения приведены в текущих рублях. Число магазинов отражает размер территории и населения, поэтому само по себе не измеряет обеспеченность жителей.",
              "", "## Источник", "",
              "Росстат, БД ПМО 2006–2020, обработка РЦНИ, версия 2.0. [Описание](https://data.rcsi.science/data-catalog/datasets/115/). Лицензия CC BY-SA 4.0.",
              "", "## Воспроизведение", "", "Запустите python prepare_results.py из папки проекта."]
    lines += ["", "## Краткие результаты", ""]
    for metric, label in LABELS.items():
        top = sorted((r for r in output if r[metric] != ""), key=lambda r: r[metric], reverse=True)[:3]
        description = ", ".join(f'{r["municipality"]} ({r[metric]:g})' for r in top)
        lines.append(f"- {label}. Наибольшие значения — {description}.")
    lines += ["", "Диаграммы показывают абсолютные количества. Для оценки обеспеченности на жителя понадобятся данные о населении за тот же год и в тех же границах.", ""]
    (OUT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("Территорий:", len(output), "Неоднозначных сочетаний:", duplicates)
    print("Результаты:", OUT)


if __name__ == "__main__":
    main()



