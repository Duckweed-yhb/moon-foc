#!/usr/bin/env python3
"""Run the fixed native control-step workload as a broad regression baseline."""

from __future__ import annotations

import pathlib
import re
import statistics
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMMAND = ["moon", "run", "examples/control_bench", "--target", "native", "--release"]
PATTERN = re.compile(
    r"CONTROL_BENCH steps=(?P<steps>\d+) "
    r"checksum=(?P<checksum>[-+0-9.eE]+) omega=(?P<omega>[-+0-9.eE]+)"
)
MAX_SECONDS = 5.0


def run_once() -> tuple[float, str]:
    started = time.perf_counter()
    process = subprocess.run(
        COMMAND, cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return time.perf_counter() - started, process.stdout


def main() -> int:
    # Compile outside the timed samples. A warm run also removes first-launch noise.
    subprocess.run(
        ["moon", "build", "examples/control_bench", "--target", "native", "--release"],
        cwd=ROOT, check=True,
    )
    _, warm_output = run_once()
    match = PATTERN.search(warm_output)
    if not match:
        raise RuntimeError(f"unexpected benchmark output: {warm_output}")
    steps = int(match.group("steps"))
    checksum = float(match.group("checksum"))
    omega = float(match.group("omega"))
    if steps != 300_000 or not (0.0 < checksum < 10.0) or not (0.0 < omega < 300.0):
        raise RuntimeError(
            f"invalid workload result: steps={steps}, checksum={checksum}, omega={omega}"
        )

    samples = [run_once()[0] for _ in range(3)]
    elapsed = statistics.median(samples)
    rate = steps / elapsed
    print(
        f"FOC native control-step baseline: {steps} steps in {elapsed:.3f}s "
        f"({rate:.0f} steps/s median of 3)"
    )
    if elapsed > MAX_SECONDS:
        raise RuntimeError(
            f"median runtime {elapsed:.3f}s exceeds broad CI ceiling {MAX_SECONDS:.1f}s"
        )
    print("FOC native control-step regression: PASS")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, subprocess.SubprocessError) as error:
        print(f"control-step baseline failed: {error}", file=sys.stderr)
        raise SystemExit(1)
