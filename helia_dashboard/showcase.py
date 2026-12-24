"""python -m helia_dashboard.showcase: replay saved runs, or start one and watch it, locally.

Never passes --live to helia, and removes API keys from the child: no paid calls.
"""

import argparse
import contextlib
import functools
import itertools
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


def steps(directory: Path) -> list[dict]:
    """The step signals written by helia_dashboard.trace, if the run was started with it."""
    out = []
    try:
        lines = (directory / "showcase-steps.jsonl").read_text(encoding="utf-8").split("\n")[:-1]
    except UNREADABLE:
        return []
    for i, line in enumerate(lines):
        try:
            step = json.loads(line)
            out.append({"id": f"now/{i}", "kind": "now", "stage": step["stage"],
                        "seed": step["seed"], "arm": step["arm"], "round": step["round"],
                        "data": step, "source": "showcase-steps.jsonl", "tag": "RECORDED"})
        except UNREADABLE:
            continue
    return out


def ordered(events: list[dict]) -> list[dict]:
    """Pipeline order, with a round's live steps ahead of its saved results."""
    info: dict = next((e["data"] for e in events if e["kind"] == "run"), {})
    seeds, arms = info.get("seeds") or [], [str(a) for a in info.get("arms") or []]

    def key(e):
        if e["kind"] in {"run", "index"}:
            return (0, 0, 0, 0, 0)
        if e["kind"] in {"failed", "report"}:
            return (2, 0, 0, 0, 0)
        seed = seeds.index(e["seed"]) if e["seed"] in seeds else 0
        arm = arms.index(e["arm"]) if e["arm"] in arms else -1
        late = {"arm_started": -1, "heldout": 10**6, "arm_done": 10**6 + 1}.get(e["kind"])
        if e["kind"] == "now" and e["stage"] == "heldout":
            return (1, seed, arm, 10**6, -1)
        step = late if late is not None else e["round"] or 0
        return (1, seed, arm, step, 0 if e["kind"] == "now" else 1)

    return sorted(events, key=key)


def arrived(directory: Path) -> list[dict]:
    """Everything saved so far, in pipeline order."""
    # The run moves on while its files are read, so one reading can hold an event but miss an earlier
    # one. The next reading has both: what two readings agree on, up to the first difference, is safe.
    try:
        first, second = (ordered(timeline(directory) + steps(directory)) for _ in range(2))
    except UNREADABLE:
        return []  # a file caught mid-write; the next poll gets it
    same = itertools.takewhile(lambda pair: pair[0]["id"] == pair[1]["id"], zip(first, second, strict=False))
    return [event for event, _ in same]


def past(now: list[dict]) -> set[str]:
    """Steps of rounds already over. Someone joining late sees those rounds from their results."""
    return {e["id"] for e in now if any(e[k] != now[-1][k] for k in ("seed", "arm", "round"))}


class Showcase(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64  # the default of 5 refuses connections when several files load at once
    # Windows lets a second server share a busy port, so an old one keeps answering. Refuse.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port: int, runs: Path, configs: Path, static: Path = STATIC,
                 home: str = "/showcase.html"):
        self.home = home
        self.runs, self.configs = Path(runs).resolve(), Path(configs).resolve()
        self.live: dict[str, tuple[Path, subprocess.Popen]] = {}
        super().__init__(("127.0.0.1", port),
                         functools.partial(ShowcaseHandler, directory=str(static)))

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
            [sys.executable, "-m", "helia_dashboard.trace", "run", str(config), "--run-id", run_id],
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
            self.path = self.server.home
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
        if not process and running(directory):
            sent = past(steps(directory))
        try:
            while True:
                # Checked before reading, so the last files are never lost.
                code = process.poll() if process else (None if running(directory) else 0)
                events = arrived(directory)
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
