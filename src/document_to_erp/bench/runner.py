"""Time Python, C++, and native/Rattle matchers on the same TSV."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from document_to_erp.bench.generate import write_dataset
from document_to_erp.demo_theme import DASHBOARD_CSS
from document_to_erp.desk_charts import PALETTE, bars, chart_row, donut
from document_to_erp.paths import REPO_ROOT

DEFAULT_N = 50_000
DATA_DIR = REPO_ROOT / "fixtures" / "bench" / "data"
RATTLE_SRC = REPO_ROOT / "rattle" / "ap_match" / "src" / "main.rs"
RATTLE_RT = REPO_ROOT / "rattle" / "ap_match" / "src" / "main.rt"
NATIVE_BIN = REPO_ROOT / "rattle" / "ap_match" / "ap_match"
CPP_DIR = REPO_ROOT / "cpp"
CPP_BIN = CPP_DIR / "ap_match"


def _python_cmd() -> list[str]:
    return [sys.executable, "-m", "document_to_erp.bench.cli"]


def _compile_cpp() -> Path | None:
    make = shutil.which("make")
    cxx = shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
    if make is None or cxx is None or not (CPP_DIR / "Makefile").is_file():
        return None
    built = subprocess.run(
        ["make", "-C", str(CPP_DIR)],
        capture_output=True,
        text=True,
    )
    if built.returncode != 0 or not CPP_BIN.is_file():
        return None
    return CPP_BIN


def _compile_rustc() -> Path | None:
    rustc = shutil.which("rustc")
    if rustc is None or not RATTLE_SRC.is_file():
        return None
    NATIVE_BIN.parent.mkdir(parents=True, exist_ok=True)
    cmd = [rustc, "-C", "opt-level=3", "-o", str(NATIVE_BIN), str(RATTLE_SRC)]
    built = subprocess.run(cmd, capture_output=True, text=True)
    if built.returncode != 0:
        return None
    return NATIVE_BIN


def _time_command(cmd: list[str], data_path: Path, repeats: int) -> tuple[float, str]:
    payload = data_path.read_bytes()
    started = time.perf_counter()
    stdout = ""
    for _ in range(repeats):
        proc = subprocess.run(
            cmd,
            input=payload,
            capture_output=True,
            check=False,
            timeout=180,
        )
        stdout = proc.stdout.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.decode("utf-8", errors="replace") or "command failed")
    elapsed = time.perf_counter() - started
    return elapsed / repeats, stdout


def _parse_native_stdout(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        if "\t" not in line:
            continue
        name, value = line.split("\t", 1)
        out[name] = int(value)
    return out


def _try_rattle_docker(data_path: Path, repeats: int) -> dict[str, Any] | None:
    if shutil.which("docker") is None:
        return None
    ping = subprocess.run(["docker", "info"], capture_output=True)
    if ping.returncode != 0:
        return None
    image = "ghcr.io/nwnuyhs/rattle"
    rel = RATTLE_RT.relative_to(REPO_ROOT).as_posix()
    data_rel = data_path.relative_to(REPO_ROOT).as_posix()
    cmd = [
        "docker",
        "run",
        "--rm",
        "--platform",
        "linux/amd64",
        "-v",
        f"{REPO_ROOT}:/work",
        "-w",
        "/work",
        image,
        "sh",
        "-c",
        f"rattle-run {rel} < {data_rel}",
    ]
    try:
        elapsed, stdout = _time_command(cmd, data_path, 1)
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return None
    return {
        "engine": "rattle-run (docker linux/amd64, unproved)",
        "seconds": elapsed,
        "counts": _parse_native_stdout(stdout),
    }


def _append_run(
    runs: list[dict[str, Any]],
    engine: str,
    seconds: float,
    n: int,
    stdout: str,
) -> None:
    runs.append(
        {
            "engine": engine,
            "seconds": seconds,
            "rows_per_sec": n / seconds if seconds else None,
            "counts": _parse_native_stdout(stdout),
        }
    )


def _winner(runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    timed = [run for run in runs if isinstance(run.get("seconds"), (int, float))]
    if not timed:
        return None
    best = min(timed, key=lambda run: float(run["seconds"]))
    return {"engine": best["engine"], "seconds": best["seconds"]}


def _resolve_data_path(n: int) -> tuple[Path, dict[str, int] | None, str]:
    exact = DATA_DIR / f"invoices-public-{n}.tsv"
    if exact.is_file():
        rows = sum(1 for line in exact.read_text(encoding="utf-8").splitlines() if line.strip())
        return exact, None, "public"
    public = sorted(DATA_DIR.glob("invoices-public-*.tsv"))
    if public:
        path = public[-1]
        rows = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
        return path, None, "public"
    generated = DATA_DIR / f"invoices-{n}.tsv"
    return generated, write_dataset(generated, n), "generated"


def run_bench(n: int = DEFAULT_N, repeats: int = 3) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    data_path, expected, source = _resolve_data_path(n)
    n = sum(1 for line in data_path.read_text(encoding="utf-8").splitlines() if line.strip())
    py_seconds, py_out = _time_command(_python_cmd(), data_path, repeats)
    py_counts = _parse_native_stdout(py_out)
    runs: list[dict[str, Any]] = [
        {
            "engine": "python (stdin CLI)",
            "seconds": py_seconds,
            "rows_per_sec": n / py_seconds if py_seconds else None,
            "counts": py_counts,
        }
    ]
    cpp = _compile_cpp()
    if cpp is not None:
        sec, stdout = _time_command([str(cpp)], data_path, repeats)
        _append_run(runs, "c++ -O3 (host)", sec, n, stdout)
    native = _compile_rustc()
    if native is not None:
        sec, stdout = _time_command([str(native)], data_path, repeats)
        _append_run(runs, "rustc -O of rattle dialect source (host)", sec, n, stdout)
    rattle = _try_rattle_docker(data_path, repeats)
    if rattle is not None:
        sec = float(rattle["seconds"])
        rattle["rows_per_sec"] = n / sec if sec else None
        runs.append(rattle)
    winner = _winner(runs)
    return {
        "n": n,
        "repeats": repeats,
        "dataset": str(data_path),
        "expected": expected,
        "runs": runs,
        "winner": winner,
        "note": (
            "Same TSV on Python, C++, and Rattle. Rattle's compiler targets "
            "x86-64 Linux. On macOS the host binary is rustc of the same dialect "
            "source. rattle-run is used when Docker is up."
        ),
    }


def write_html(report: dict[str, Any], path: Path) -> Path:
    rows = []
    for run in report["runs"]:
        rps = run.get("rows_per_sec")
        rps_s = f"{rps:,.0f}" if isinstance(rps, float) else "—"
        rows.append(
            f"<tr><td>{run['engine']}</td><td>{run['seconds']*1000:.1f} ms</td>"
            f"<td>{rps_s}</td></tr>"
        )
    counts = report["runs"][0]["counts"] if report["runs"] else {}
    count_rows = "".join(
        f"<tr><td>{k}</td><td>{v}</td></tr>"
        for k, v in counts.items()
        if k != "rows"
    )
    winner = report.get("winner") or {}
    winner_line = ""
    if winner.get("engine"):
        winner_line = (
            f"<p class='lead'>Faster on this run: {winner['engine']} "
            f"({float(winner['seconds']) * 1000:.1f} ms).</p>"
        )
    throughput = []
    colors = [PALETTE["accent"], PALETTE["ok"], PALETTE["alt"]]
    for idx, run in enumerate(report["runs"]):
        rps = float(run.get("rows_per_sec") or 0)
        throughput.append((str(run["engine"]), rps, colors[idx % len(colors)]))
    mix = []
    mix_colors = {
        "posted": PALETTE["ok"],
        "posted_variance": PALETTE["ok"],
        "payment_hold": PALETTE["warn"],
    }
    for key, value in counts.items():
        if key in {"rows", "slowest_vendor_code", "slowest_us"} or not isinstance(value, (int, float)):
            continue
        if str(key).startswith("reconcile_"):
            continue
        mix.append((str(key).replace("_", " "), float(value), mix_colors.get(str(key), PALETTE["bad"])))
    mix = sorted(mix, key=lambda row: row[1], reverse=True)[:8]
    short = []
    for idx, run in enumerate(report["runs"]):
        name = str(run["engine"])
        if name.startswith("python"):
            label = "Python"
        elif name.startswith("c++"):
            label = "C++"
        else:
            label = "Rattle"
        short.append((label, float(run.get("rows_per_sec") or 0), colors[idx % len(colors)]))
        throughput[idx] = (label, throughput[idx][1], throughput[idx][2])
    charts = chart_row(
        donut("Share of rows / s", short),
        '<div class="chart-stack">'
        + bars("Throughput by engine", throughput, " /s")
        + bars("Top outcomes (Python)", mix)
        + "</div>",
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>AP match bench</title>
  <style>
{DASHBOARD_CSS}
    .kpis {{ grid-template-columns: repeat(3, minmax(8.5rem, 1fr)); }}
  </style>
</head>
<body>
  <div class="shell">
  <header class="topbar">
    <div>
      <div class="brand">Alpenwerk AP · match bench</div>
      <h1>Match bench — {report['n']} invoices</h1>
      <p class="lead">{report['note']}</p>
    </div>
  </header>
  {winner_line}
  {charts}
  <div class="card">
  <table>
    <thead><tr><th>Engine</th><th>Mean wall time</th><th>Rows / s</th></tr></thead>
    <tbody>
{''.join(rows)}
    </tbody>
  </table>
  </div>
  <h2>Trace a row</h2>
  <p class="note">Every engine takes <code>--outcome NAME</code> and prints the raw TSV rows
  that land on that outcome. Same table, same rows, so Thomas can pull a sample for
  <code>duplicate_window</code> from Python, C++, or Rattle and compare.</p>
  <div class="cli-window">
    <div class="cli-chrome"><i></i><i></i><i></i></div>
    <pre>python -m document_to_erp.bench.cli --outcome payment_hold &lt; rows.tsv
./cpp/ap_match --outcome payment_hold &lt; rows.tsv
rustc -C opt-level=3 -o rattle/ap_match/ap_match rattle/ap_match/src/main.rs
./rattle/ap_match/ap_match --outcome payment_hold &lt; rows.tsv</pre>
  </div>
  <h2>Outcome mix (Python)</h2>
  <div class="card">
  <table>
    <thead><tr><th>Reason</th><th>Count</th></tr></thead>
    <tbody>
{count_rows}
    </tbody>
  </table>
  </div>
  </div>
</body>
</html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
