"""python -m helia_dashboard [RUN_DIR]: build a static dashboard and serve it on this machine."""

import argparse
import html
import json
import shutil
import sys
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from helia_dashboard.data import build

STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'")


def _real(manifest: Path) -> bool:
    try:
        value = json.loads(manifest.read_text(encoding="utf-8"))
        return value["status"] == "complete" and value["synthetic"] is False
    except (OSError, ValueError, KeyError, TypeError):
        return False


def latest_run(runs: Path) -> Path:
    """The newest finished real run, or else the newest run of any kind."""
    manifests = sorted(runs.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime)
    if not manifests:
        raise ValueError(f"No runs under {runs}. Try: uv run helia run configs/demo.yaml")
    return next(filter(_real, reversed(manifests)), manifests[-1]).parent


def export(run_dir: Path, out: Path) -> Path:
    """Write the dashboard to `out`. The run directory is only ever read."""
    run_dir, out = Path(run_dir).resolve(), Path(out).resolve()
    if out.is_relative_to(run_dir) or run_dir.is_relative_to(out):
        raise ValueError("--out must be outside the run directory, and must not contain it")
    data = build(run_dir)
    shutil.copytree(STATIC, out, dirs_exist_ok=True)
    copies = out / "artifacts"
    copies.mkdir(exist_ok=True)
    for artifact in data["artifacts"]:
        name, target = artifact["name"], copies / artifact["name"]
        target.unlink(missing_ok=True)  # never leave a previous run's file behind
        if artifact["state"] != "ok":
            continue
        shutil.copyfile(run_dir / name, target)
        if name == "report.html" and data["banner"]:
            _stamp(target, data["banner"])
    (out / "data.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    return out


def _stamp(report: Path, banner: str) -> None:
    """Put the warning on the copied report, on screen and on every printed page."""
    mark = (
        "<style>.helia-stamp{position:sticky;top:0;background:#171c1b;color:#ffd23f;"
        "padding:.6em;font-weight:700;text-align:center}"
        "@media print{.helia-stamp{position:fixed;left:0;right:0}body{padding-top:3em}}</style>"
        f'<div class="helia-stamp">{html.escape(banner)}</div>'
    )
    text = report.read_text(encoding="utf-8")
    text = text.replace("<body>", "<body>" + mark, 1) if "<body>" in text else mark + text
    report.write_text(text, encoding="utf-8")


class Handler(SimpleHTTPRequestHandler):
    # Windows registry entries can map .js to text/plain, which blocks ES modules.
    extensions_map = {  # noqa: RUF012
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml",
        ".woff2": "font/woff2", ".md": "text/plain; charset=utf-8", ".csv": "text/csv",
    }

    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        pass


def server(out: Path, port: int) -> ThreadingHTTPServer:
    from helia_dashboard.showcase import Showcase  # showcase imports this module

    return Showcase(port, Path("runs"), Path("configs"), static=out, home="/index.html")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m helia_dashboard", description=__doc__)
    parser.add_argument("run_dir", type=Path, nargs="?", help="default: newest finished real run in ./runs, else the newest run")
    parser.add_argument("--out", type=Path, help="default: runs/_dashboard/<run name>")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-serve", action="store_true", help="only write the files")
    parser.add_argument("--open", action="store_true", help="open a browser")
    args = parser.parse_args(argv)
    try:
        run_dir = args.run_dir or latest_run(Path("runs"))
        out = export(run_dir, args.out or Path("runs/_dashboard") / run_dir.resolve().name)
        print(f"Read   {run_dir.resolve()}\nWrote  {out}", flush=True)
        if args.no_serve:
            return
        with server(out, args.port) as httpd:
            url = f"http://127.0.0.1:{httpd.server_port}/"
            print(f"Serving {url}  (Ctrl+C to stop)", flush=True)
            if args.open:
                webbrowser.open(url)
            httpd.serve_forever()
    except (ValueError, OSError) as exc:
        parser.exit(1, f"helia_dashboard: {exc}\n")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
