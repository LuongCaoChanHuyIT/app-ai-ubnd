#!/usr/bin/env python3
"""Strict full-stack continuous verification loop & wave telemetry runner."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import subprocess
import sys
import time


@dataclass(frozen=True)
class GateStepResult:
    name: str
    passed: bool
    duration_sec: float
    exit_code: int
    summary: str


def has_resource_warning(output: str) -> bool:
    """Detect ResourceWarning even when emitted inside a CPython __del__ finalizer."""
    return "ResourceWarning" in output


def _extract_summary(step_name: str, output: str, exit_code: int) -> str:
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    if has_resource_warning(output):
        return f"ResourceWarning detected in output (exit={exit_code})"
    if "Backend" in step_name:
        m = re.search(r"Ran\s+(\d+)\s+tests\s+in\s+([0-9.]+s)", output)
        if m and exit_code == 0:
            return f"Ran {m.group(1)} tests in {m.group(2)} — OK (0 ResourceWarning)"
    if "Frontend Node Tests" in step_name:
        m_pass = re.search(r"#\s*pass\s+(\d+)", output)
        m_fail = re.search(r"#\s*fail\s+(\d+)", output)
        if m_pass:
            fails = m_fail.group(1) if m_fail else "0"
            return f"pass {m_pass.group(1)} / fail {fails}"
    if lines:
        return lines[-1][:140]
    return "OK" if exit_code == 0 else f"Failed (exit={exit_code})"


def _run_step(
    name: str,
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    fail_on_resource_warning: bool = False,
    timeout_sec: int = 240,
) -> GateStepResult:
    merged_env = dict(os.environ)
    if env:
        merged_env.update(env)

    t0 = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=merged_env,
        capture_output=True,
        text=True,
        timeout=timeout_sec,
        check=False,
    )
    dt = round(time.monotonic() - t0, 2)
    combined = f"{proc.stdout}\n{proc.stderr}"
    rw_failed = fail_on_resource_warning and has_resource_warning(combined)
    passed = proc.returncode == 0 and not rw_failed
    summary = _extract_summary(name, combined, proc.returncode)
    if not passed:
        tail = "\n".join(combined.strip().splitlines()[-25:])
        print(f"\n[FAIL] {name} (exit={proc.returncode}, {dt:.2f}s):\n{tail}", file=sys.stderr)
    return GateStepResult(
        name=name,
        passed=passed,
        duration_sec=dt,
        exit_code=proc.returncode if not rw_failed else max(1, proc.returncode),
        summary=summary,
    )


def run_gate_suite(
    *,
    repo_root: Path,
    include_build: bool = True,
    include_live: bool = False,
) -> list[GateStepResult]:
    root = repo_root.resolve()
    py_bin = root / ".venv" / "bin" / "python"
    python_exe = str(py_bin) if py_bin.is_file() else sys.executable
    app_dir = root / "app"

    steps: list[GateStepResult] = []

    steps.append(
        _run_step(
            "Backend Strict Unittest (-W error::ResourceWarning)",
            [
                python_exe,
                "-W",
                "error::ResourceWarning",
                "-m",
                "unittest",
                "discover",
                "-s",
                "backend/tests",
                "-p",
                "test_*.py",
            ],
            cwd=root,
            env={"PYTHONWARNINGS": "error::ResourceWarning"},
            fail_on_resource_warning=True,
        )
    )

    steps.append(
        _run_step(
            "Frontend Node Tests (npm test)",
            ["npm", "test"],
            cwd=app_dir,
        )
    )

    steps.append(
        _run_step(
            "Frontend Typecheck (react-router typegen && tsc)",
            ["npm", "run", "typecheck"],
            cwd=app_dir,
        )
    )

    if include_build:
        steps.append(
            _run_step(
                "Frontend Production SSR Build (npm run build)",
                ["npm", "run", "build"],
                cwd=app_dir,
            )
        )
        ssr_smoke_js = (
            'import http from "node:http"; '
            'import handler from "./api/ssr.js"; '
            "const srv = http.createServer(handler); "
            'await new Promise((r) => srv.listen(0, "127.0.0.1", r)); '
            "const { port } = srv.address(); "
            "const res = await fetch(`http://127.0.0.1:${port}/hello-check`); "
            "const html = await res.text(); "
            "srv.close(); "
            'if (res.status !== 200 || !html.includes("Bộ Trợ lý AI")) process.exit(1); '
            'console.log(`SSR /hello-check HTTP ${res.status} OK`);'
        )
        steps.append(
            _run_step(
                "Vercel Node SSR Entrypoint Smoke (api/ssr.js)",
                ["node", "--input-type=module", "-e", ssr_smoke_js],
                cwd=app_dir,
                env={"API_BASE_URL": "http://127.0.0.1:1"},
            )
        )

    if include_live:
        steps.append(
            _run_step(
                "Live Vercel + Render E2E Verification (--ipv4)",
                [
                    python_exe,
                    str(root / "deploy" / "scripts" / "verify-live-deployment.py"),
                    "--ipv4",
                ],
                cwd=root,
                timeout_sec=120,
            )
        )

    return steps


def format_wave_markdown(
    wave_num: int,
    label: str,
    results: list[GateStepResult],
    notes: list[str] | None = None,
) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    all_ok = all(r.passed for r in results)
    total_sec = sum(r.duration_sec for r in results)
    overall = "PASS" if all_ok else "FAIL"

    lines = [
        f"## Wave {wave_num} — {label}",
        f"- **Timestamp:** `{stamp}` | **Status:** **{overall}** | **Total Duration:** `{total_sec:.2f}s`",
        "",
        "| Gate Step | Status | Duration | Summary |",
        "| :--- | :---: | :---: | :--- |",
    ]
    for r in results:
        badge = "PASS" if r.passed else "FAIL"
        safe_sum = r.summary.replace("|", "\\|")
        lines.append(f"| {r.name} | `{badge}` | `{r.duration_sec:.2f}s` | {safe_sum} |")

    if notes:
        lines.append("")
        lines.append("**Wave Notes:**")
        for note in notes:
            lines.append(f"- {note}")

    lines.append("")
    return "\n".join(lines)


def append_wave_log(log_path: Path, markdown_block: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        header = (
            "# Nhật Ký Vòng Lặp Kiểm Thử Toàn Diện Liên Tục (Continuous QA Loop Ledger)\n\n"
            "Tệp này ghi nhận tự động kết quả kiểm chứng thực tế qua từng Wave kiểm thử đối kháng.\n\n---\n\n"
        )
        log_path.write_text(header + markdown_block + "\n", encoding="utf-8")
    else:
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write("\n" + markdown_block + "\n")


def main(argv: list[str] | None = None) -> int:
    repo_default = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Run strict full-stack test waves and append QA loop telemetry."
    )
    parser.add_argument("--repo-root", type=Path, default=repo_default)
    parser.add_argument("--waves", type=int, default=1)
    parser.add_argument("--wave-start", type=int, default=1)
    parser.add_argument("--label", default="Continuous Verification Gate")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--note", action="append", default=[])
    parser.add_argument(
        "--log-file",
        type=Path,
        default=repo_default / "docs" / "QA_CONTINUOUS_LOOP_LOG.md",
    )
    args = parser.parse_args(argv)

    waves = max(1, int(args.waves))
    for offset in range(waves):
        wave_id = args.wave_start + offset
        label = args.label if waves == 1 else f"{args.label} (#{offset + 1})"
        results = run_gate_suite(
            repo_root=args.repo_root,
            include_build=not args.skip_build,
            include_live=args.live,
        )
        md = format_wave_markdown(wave_id, label, results, notes=args.note or None)
        append_wave_log(args.log_file, md)
        print(md)
        if not all(r.passed for r in results):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
