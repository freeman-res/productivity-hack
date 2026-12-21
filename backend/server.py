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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run")
    mode.add_argument("--extra", action="store_true", help="Последний полный эксперимент с GHCN-Daily")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--calculators", action="store_true", help="Открыть расчёты хозяйства")
    mode.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    path = None if args.demo else latest(args.run, extra=args.extra)
    if args.extra and path is None:
        raise SystemExit(r"Сначала завершите обучение через scripts\train_weather_extra.cmd")
    if path:
        print("Серия IV", path)
        data = build(path)
        print(data["manifest"]["counts"])
    else:
        print("Демо с синтетическими данными")
        data = None
    serve(data, not args.no_browser, path=path, open_calculators=args.calculators)
