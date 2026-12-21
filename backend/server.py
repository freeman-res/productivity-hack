"""Offline demo. Only static build files and five processed tables are exposed."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlsplit
import webbrowser

if __package__:
    from .series import ROOT, build, latest
    from .calculators import Calculators
else:
    from series import ROOT, build, latest
    from calculators import Calculators


def serve(data, browser=True, *, path=None, open_calculators=False):
    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").exists():
        raise SystemExit("Откройте frontend и выполните npm ci и npm run build")
    cache = {
        "/" + p.relative_to(dist).as_posix(): p.read_bytes()
        for p in dist.rglob("*")
        if p.is_file()
    }
    calc = Calculators(path, data) if data and path else None
    for filename in ("index.html", "page.js", "style.css", "entry.js"):
        cache["/calculators/" + filename] = (ROOT / "calculators" / filename).read_bytes()
    cache["/calculators/"] = cache["/calculators"] = cache["/calculators/index.html"]
    # Render the optional model comparison into the page without changing the five JSON tables.
    if path and (path / "metrics.csv").is_file():
        import csv
        from html import escape
        with (path / "metrics.csv").open(encoding="utf-8-sig", newline="") as stream:
            scores = [
                {k: row[k] for k in ("category", "crop", "year", "model", "MAE", "WAPE_pct", "n", "selected")}
                for row in csv.DictReader(stream)
                if row["stage"] == "test" and row["area"] == "Tula"
                and row["model"] in ("history3", "direct_winter", "delta_winter")
            ]
        tag = '<meta name="regional-scores" content="' + escape(json.dumps(scores)) + '">'
        cache["/index.html"] = cache["/index.html"].replace(b"</head>", tag.encode() + b"</head>")
    cache["/"] = cache["/index.html"]
    if data:
        cache.update(
            {
                "/data/"
                + k
                + ".json": json.dumps(v, ensure_ascii=False, allow_nan=False).encode()
                for k, v in data.items()
            }
        )

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, result):
            payload = json.dumps(result, default=float, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            if urlsplit(self.path).path != "/api/calculators":
                return self.send_error(404)
            if not calc:
                return self.reply(503, {"error": "Выберите запуск с реальными прогнозами"})
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "Нужен application/json"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    return self.reply(400, {"error": "Ожидается до 4096 байт JSON"})
                body = json.loads(self.rfile.read(size).decode("utf-8"), parse_float=str)
                result = calc.calculate(body)
            except (UnicodeError, json.JSONDecodeError, RecursionError):
                return self.reply(400, {"error": "Проверьте формат JSON"})
            except ValueError as exc:
                return self.reply(422, {"error": str(exc)})
            except (OSError, KeyError, ArithmeticError):
                return self.reply(503, {"error": "Данные расчёта недоступны. Проверьте комплект прогнозов."})
            self.reply(200, result)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path not in cache:
                return self.send_error(404)
            self.send_response(200)
            self.send_header(
                "Content-Type",
                {
                    "js": "text/javascript",
                    "css": "text/css",
                    "svg": "image/svg+xml",
                    "json": "application/json",
                    "geojson": "application/geo+json",
                }.get(path.split(".")[-1], "text/html")
                + "; charset=utf-8",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(cache[path])))
            self.end_headers()
            self.wfile.write(cache[path])

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url = "http://127.0.0.1:%s/" % server.server_port + ("" if data else "?demo=1")
        if open_calculators and data:
            url += "calculators/"
        print(url, "   Ctrl+C — остановить", flush=True)
        if browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def bundled():
    folder = ROOT / "frontend/dist/data"
    snapshot = ROOT / "backend/snapshot"
    names = ("manifest", "places", "forecast", "actuals", "check")
    data = {name: json.loads((folder / f"{name}.json").read_text(encoding="utf-8")) for name in names}
    meta = data["manifest"]
    if not meta.get("run_id") or not data["forecast"]:
        raise ValueError("Нет готовых прогнозов. Соберите данные или укажите --run.")
    if (snapshot / "run_id.txt").read_text(encoding="utf-8").strip() != meta["run_id"]:
        raise ValueError("Версии прогноза и данных проверки не совпадают. Пересоберите сайт.")
    for name in names[1:]:
        if len(data[name]) != meta["counts"][name]:
            raise ValueError(f"Неполная таблица {name}. Пересоберите сайт.")
    return data, snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run")
    mode.add_argument("--extra", action="store_true", help="Последний полный эксперимент с GHCN-Daily")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--calculators", action="store_true", help="Открыть расчёты хозяйства")
    mode.add_argument("--bundled", action="store_true", help="Открыть встроенные результаты")
    mode.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    path = None if args.demo or args.bundled else latest(args.run, extra=args.extra)
    if args.extra and path is None:
        raise SystemExit(r"Сначала завершите обучение через scripts\train_weather_extra.cmd")
    if path:
        print("Серия IV", path)
        data = build(path)
        print(data["manifest"]["counts"])
    elif not args.demo:
        try:
            data, path = bundled()
        except (OSError, ValueError, KeyError) as exc:
            raise SystemExit(f"Не удалось открыть встроенные данные. {exc}")
        print("Серия IV", data["manifest"]["run_id"], data["manifest"]["counts"])
    else:
        print("Демо с синтетическими данными")
        data = None
    serve(data, not args.no_browser, path=path, open_calculators=args.calculators)
