import json
import sqlite3
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DB = ROOT / "rcsi_udmurtia.sqlite"


def query(sql, params=()):
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, params)]


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        p = parse_qs(url.query)
        district = p.get("district", [""])[0]
        indicator = p.get("indicator", [""])[0]
        year = p.get("year", [""])[0]
        try:
            if url.path == "/":
                self.reply((ROOT / "viewer.html").read_bytes(), "text/html; charset=utf-8")
                return
            level = "json_extract(details_json, '$.mun_level') = '1'"
            if url.path == "/api/districts":
                rows = query("SELECT DISTINCT oktmo, municipality FROM observations WHERE "
                    + level + " AND json_extract(details_json, '$.mun_type') IN ('7','10')"
                    + " AND oktmo <> '' ORDER BY municipality")
            elif url.path == "/api/indicators":
                rows = query("SELECT DISTINCT indicator_id, indicator, unit FROM observations WHERE "
                    + level + " AND oktmo=? ORDER BY indicator", (district,))
            elif url.path == "/api/years":
                rows = query("SELECT DISTINCT year FROM observations WHERE " + level
                    + " AND oktmo=? AND indicator_id=? ORDER BY year DESC", (district, indicator))
            elif url.path == "/api/values":
                rows = query("SELECT value, unit, period, details_json FROM observations WHERE "
                    + level + " AND oktmo=? AND indicator_id=? AND year=?", (district, indicator, year))
                base = {"id_rosstat", "indicator", "region", "mun_level", "mun_type",
                        "munr", "municipality", "oktmo", "year", "value", "unit", "period"}
                for row in rows:
                    details = json.loads(row.pop("details_json"))
                    row["categories"] = {k: v for k, v in details.items()
                                         if k not in base and v not in ("", "-1", None)}
            else:
                self.reply(b"Not found", "text/plain", 404)
                return
            self.reply(json.dumps(rows, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.reply(json.dumps({"error": str(exc)}).encode(), "application/json", 500)


if __name__ == "__main__":
    if not DB.exists():
        raise SystemExit(f"База не найдена: {DB}")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"Откройте {address}. Для остановки нажмите Ctrl+C.")
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
