"""Load test: a big table and several people using it at once.

    python scripts/load_test.py --rows 5000000 --users 5 --pids 1234,5678

It makes a CSV of ``--rows`` rows, uploads it, then for ``--seconds`` seconds has ``--users``
people browse it (pages, sorts, filters, the column summary) while one model is trained and the
whole table is scored in the background. It prints the time each kind of request took and the most
memory the server processes (``--pids`` and their children) used. Needs ``psutil`` and ``numpy``.
"""

import argparse
import json
import random
import statistics
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import psutil

CHUNK = 500_000


def make_csv(path: Path, rows: int) -> None:
    rng = np.random.default_rng(7)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("id,a,b,c,d,region,label\n")
        done = 0
        while done < rows:
            n = min(CHUNK, rows - done)
            a = rng.normal(size=n).round(4)
            b = rng.normal(size=n).round(4)
            c = rng.integers(0, 100, n)
            d = rng.random(n).round(4)
            region = rng.choice(["n", "s", "e", "w"], n)
            score = a * 2 + b - d + (region == "n") * 0.8 + rng.normal(0, 0.7, n)
            label = np.where(score > 0.5, "yes", "no")
            ids = np.arange(done, done + n)
            handle.write(
                "".join(
                    f"{ids[i]},{a[i]},{b[i]},{c[i]},{d[i]},{region[i]},{label[i]}\n"
                    for i in range(n)
                )
            )
            done += n


class Api:
    def __init__(self, base: str, cookie: str | None) -> None:
        self.base = base
        self.cookie = cookie

    def call(self, method: str, path: str, body: Any = None, raw: Any = None, length: int | None = None) -> Any:
        headers: dict[str, str] = {}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if body is not None:
            raw = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if length is not None:
            headers["Content-Length"] = str(length)
        request = urllib.request.Request(self.base + path, data=raw, method=method, headers=headers)
        with urllib.request.urlopen(request, timeout=600) as response:
            return json.loads(response.read() or b"null")

    def wait(self, job_id: int, seconds: int = 3600) -> dict[str, Any]:
        for _ in range(seconds):
            job = self.call("GET", f"/api/jobs/{job_id}")
            if job["status"] not in ("queued", "running"):
                return dict(job)
            time.sleep(1)
        raise SystemExit(f"job {job_id} did not finish")


class MemoryWatch(threading.Thread):
    """Samples the resident memory of some processes and everything they started."""

    def __init__(self, pids: list[int]) -> None:
        super().__init__(daemon=True)
        self.pids = pids
        self.peak = 0
        self.stop = threading.Event()

    def run(self) -> None:
        while not self.stop.wait(0.5):
            total = 0
            for pid in self.pids:
                try:
                    parent = psutil.Process(pid)
                    for proc in [parent, *parent.children(recursive=True)]:
                        try:
                            total += proc.memory_info().rss
                        except psutil.Error:
                            continue
                except psutil.Error:
                    continue
            self.peak = max(self.peak, total)


def browse(api: Api, dataset: int, columns: list[str], until: float, out: dict[str, list[float]], errors: list[str]) -> None:
    rng = random.Random()
    base = f"/api/datasets/{dataset}/versions/1"
    while time.time() < until:
        kind = rng.choice(["page", "page", "sort", "filter", "profile", "jobs"])
        if kind == "page":
            path = f"{base}/rows?offset={rng.randrange(0, 1_000_000)}&limit=100"
        elif kind == "sort":
            path = f"{base}/rows?offset=0&limit=100&sort={rng.choice(columns)}&desc=true"
        elif kind == "filter":
            flt = json.dumps([{"column": "c", "op": "gt", "value": str(rng.randrange(0, 100))}])
            path = f"{base}/rows?offset=0&limit=100&filters={urllib.parse.quote(flt)}"
        elif kind == "profile":
            path = f"{base}/profile"
        else:
            path = "/api/jobs/summary"
        started = time.perf_counter()
        try:
            api.call("GET", path)
            out[kind].append(time.perf_counter() - started)
        except Exception as error:  # noqa: BLE001 - a load test reports every failure
            errors.append(f"{kind}: {type(error).__name__} {error}")
        time.sleep(rng.uniform(0.2, 1.0))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--rows", type=int, default=5_000_000)
    parser.add_argument("--users", type=int, default=5)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--pids", default="", help="server process ids, comma separated")
    parser.add_argument("--cookie", default=None, help="mltp_session=... when logins are on")
    args = parser.parse_args()

    api = Api(args.base, args.cookie)
    watch = MemoryWatch([int(p) for p in args.pids.split(",") if p])
    watch.start()

    with tempfile.TemporaryDirectory() as tmp:
        csv = Path(tmp) / "load.csv"
        started = time.time()
        make_csv(csv, args.rows)
        print(f"csv: {csv.stat().st_size / 1024**2:.0f} MB in {time.time() - started:.0f} s", flush=True)
        started = time.time()
        with csv.open("rb") as handle:
            up = api.call("POST", "/api/datasets/upload?filename=load.csv", raw=handle, length=csv.stat().st_size)
        job = api.wait(up["job_id"])
        print(f"import: {job['status']} in {time.time() - started:.0f} s", flush=True)
    dataset = up["dataset_id"]
    for _ in range(600):  # the column summary is made after the import
        if api.call("GET", f"/api/datasets/{dataset}/versions/1/profile")["status"] in ("ready", "failed"):
            break
        time.sleep(1)
    detail = api.call("GET", f"/api/datasets/{dataset}")
    columns = [c["name"] for c in detail["versions"][0]["columns"]]
    print(f"table: {detail['versions'][0]['rows']:,} rows", flush=True)

    latencies: dict[str, list[float]] = defaultdict(list)
    errors: list[str] = []
    train = api.call(
        "POST", "/api/runs",
        {"dataset_id": dataset, "target": "label", "model": "lightgbm", "use_gpu": False},
    )
    until = time.time() + args.seconds
    users = [
        threading.Thread(target=browse, args=(api, dataset, columns, until, latencies, errors))
        for _ in range(args.users)
    ]
    for user in users:
        user.start()
    trained = api.wait(train["job_id"])
    run = api.call("GET", f"/api/runs/{train['run_id']}")
    print(f"training while {args.users} users browse: {trained['status']}, accuracy {run['metrics'] and run['metrics']['accuracy']}", flush=True)
    started = time.time()
    batch = api.call("POST", f"/api/models/{train['run_id']}/predict-batch", {"dataset_id": dataset, "format": "parquet"})
    scored = api.wait(batch["job_id"])
    print(f"scoring every row: {scored['status']} in {time.time() - started:.0f} s, worker peak {scored['result'] and scored['result'].get('peak_memory_mb')} MB", flush=True)
    for user in users:
        user.join()

    watch.stop.set()
    print("\nrequest times in seconds while all of that ran:")
    for kind, values in sorted(latencies.items()):
        values.sort()
        p95 = values[int(len(values) * 0.95) - 1] if len(values) >= 20 else values[-1]
        print(f"  {kind:8} n={len(values):4} median={statistics.median(values):.3f} p95={p95:.3f} max={values[-1]:.3f}")
    print(f"errors: {len(errors)}", *errors[:5], sep="\n  ")
    print(f"peak memory of the server processes: {watch.peak / 1024**2:.0f} MB")


if __name__ == "__main__":
    main()
