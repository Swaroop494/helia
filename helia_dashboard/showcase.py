"""python -m helia_dashboard.showcase: replay saved runs, or start one and watch it, locally.

Never passes --live to helia, and removes API keys from the child: no paid calls.
"""

import argparse
import contextlib
import functools
import json
import os
import re
import subprocess
import sys
import time
import uuid
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yaml

from helia.locking import process_dead
from helia_dashboard.__main__ import STATIC, Handler
from helia_dashboard.timeline import timeline

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
UNREADABLE = (OSError, ValueError, TypeError, KeyError, AttributeError)


def running(directory: Path) -> bool:
    """True while a run started elsewhere (e.g. from a terminal) still has a live owner."""
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        owner = json.loads((directory / ".lock").read_text(encoding="utf-8"))
        return manifest["status"] == "running" and not process_dead(owner["pid"])
    except UNREADABLE:
        return False


class Showcase(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, runs: Path, configs: Path):
        self.runs, self.configs = Path(runs).resolve(), Path(configs).resolve()
        self.live: dict[str, tuple[Path, subprocess.Popen]] = {}
        super().__init__(("127.0.0.1", port),
                         functools.partial(ShowcaseHandler, directory=str(STATIC)))

    def server_close(self):
        for _, process in self.live.values():
            process.kill()
        super().server_close()

    def run_list(self) -> list[dict]:
        out = []
        for path in sorted(self.runs.glob("*/manifest.json"), key=lambda p: -p.stat().st_mtime):
            try:
                m = json.loads(path.read_text(encoding="utf-8"))
                out.append({"id": path.parent.name, "backend": m["config"].get("backend"),
                            "status": m.get("status"), "active": running(path.parent)})
            except UNREADABLE:
                continue
        return out

    def run_dir(self, run_id: str) -> Path | None:
        if run_id in self.live:
            return self.live[run_id][0]
        path = self.runs / run_id
        return path if NAME.fullmatch(run_id) and (path / "manifest.json").is_file() else None

    def start(self, name: str) -> dict:
        config = self.configs / name
        if not NAME.fullmatch(name) or config.suffix != ".yaml" or not config.is_file():
            raise ValueError("Unknown config")
        settings = yaml.safe_load(config.read_text(encoding="utf-8"))
        # A fresh id: the same id would resume the finished run and produce nothing to watch.
        run_id = f"live-{uuid.uuid4().hex[:10]}"
        directory = (config.parent / str(settings.get("runs", "runs"))).resolve() / run_id
        env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
        process = subprocess.Popen(
            [sys.executable, "-c", "from helia.cli import main; main()",
             "run", str(config), "--run-id", run_id],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.live[run_id] = (directory, process)
        return {"run": run_id, "pid": process.pid}


class ShowcaseHandler(Handler):
    server: Showcase

    def _local(self) -> bool:
        # A web page elsewhere must not reach this server through DNS rebinding.
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _json(self, value, status: int = 200) -> None:
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._local():
            return self._json({"error": "forbidden"}, 403)
        url = urlsplit(self.path)
        run_id = parse_qs(url.query).get("run", [""])[0]
        if url.path == "/":
            self.path = "/showcase.html"
        elif url.path == "/api/runs":
            return self._json({
                "runs": self.server.run_list(),
                "configs": sorted(p.name for p in self.server.configs.glob("*.yaml"))})
        elif url.path in {"/api/timeline", "/api/live"}:
            directory = self.server.run_dir(run_id)
            if directory is None:
                return self._json({"error": "unknown run"}, 404)
            if url.path == "/api/live":
                return self._stream(run_id, directory)
            try:
                return self._json(timeline(directory))
            except UNREADABLE as exc:
                return self._json({"error": f"unreadable run: {type(exc).__name__}"}, 422)
        return super().do_GET()

    def do_POST(self):
        # The custom header forces a CORS preflight, which this server never grants.
        if not self._local() or self.headers.get("X-Helia") != "1" or self.path != "/api/start":
            return self._json({"error": "forbidden"}, 403)
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 1000)
            return self._json(self.server.start(str(json.loads(self.rfile.read(length))["config"])))
        except (*UNREADABLE, yaml.YAMLError) as exc:
            return self._json({"error": str(exc)[:200]}, 400)

    def _send(self, name: str, value) -> None:
        self.wfile.write(f"event: {name}\ndata: {json.dumps(value)}\n\n".encode())
        self.wfile.flush()

    def _stream(self, run_id: str, directory: Path) -> None:
        process = self.server.live[run_id][1] if run_id in self.server.live else None
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        sent: set[str] = set()
        try:
            while True:
                # Checked before reading, so the last files are never lost.
                code = process.poll() if process else (None if running(directory) else 0)
                try:
                    events = timeline(directory) if directory.is_dir() else []
                except UNREADABLE:
                    events = []  # a file caught mid-write; the next poll gets it
                for event in events:
                    if event["id"] not in sent:
                        sent.add(event["id"])
                        self._send("step", event)
                if code is not None:
                    if not process and any(e["kind"] == "failed" for e in events):
                        code = 1
                    self._send("exit", {"code": code})
                    return
                self.wfile.write(b": alive\n\n")
                self.wfile.flush()
                time.sleep(0.3)
        except ConnectionError:
            return


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m helia_dashboard.showcase", description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"), help="runs to list")
    parser.add_argument("--configs", type=Path, default=Path("configs"), help="startable configs")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--bundle", type=Path, help="save RUN_DIR as the offline emergency replay")
    args = parser.parse_args(argv)
    if args.bundle:
        events = timeline(args.bundle)
        if not events:
            parser.exit(1, f"No readable run at {args.bundle}\n")
        (STATIC / "emergency.json").write_text(json.dumps(events), encoding="utf-8")
        print(f"Bundled {len(events)} events")
        return
    with Showcase(args.port, args.runs, args.configs) as httpd:
        url = f"http://127.0.0.1:{httpd.server_port}/"
        print(f"Showcase {url}  (Ctrl+C to stop)", flush=True)
        if args.open:
            webbrowser.open(url)
        with contextlib.suppress(KeyboardInterrupt):
            httpd.serve_forever()


if __name__ == "__main__":
    main()
