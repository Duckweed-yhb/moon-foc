#!/usr/bin/env python3
"""Compare the MoonBit current-loop example with an independent Python model.

The reference reimplements only the equations stated in the README: a discrete
PI with conditional integration and the zero-speed q-axis RL plant.  It does
not import or derive expected values from the MoonBit library.
"""

from __future__ import annotations

import math
import pathlib
import re
import subprocess
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
TRACE_RE = re.compile(
    r"^t=(?P<t>[-+0-9.eE]+)s  id=(?P<id>[-+0-9.eE]+) A  "
    r"iq=(?P<iq>[-+0-9.eE]+) A  vd=(?P<vd>[-+0-9.eE]+) V  "
    r"vq=(?P<vq>[-+0-9.eE]+) V"
)


def clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def reference_trace() -> list[tuple[float, float, float, float, float]]:
    resistance = 0.5
    inductance = 0.001
    dt = 1.0e-4
    kp = 2.0
    ki = 1000.0
    current_ref = 2.0
    low, high = -12.0, 12.0
    integral = 0.0
    current = 0.0
    trace = []

    for step in range(2000):
        error = current_ref - current
        increment = ki * error * dt
        candidate = integral + increment
        raw = kp * error + candidate
        voltage = clamp(raw, low, high)
        pushing_high = raw > high and increment > 0.0
        pushing_low = raw < low and increment < 0.0
        if not (pushing_high or pushing_low):
            integral = candidate

        if step % 200 == 0:
            trace.append((step * dt, 0.0, current, 0.0, voltage))

        derivative = (voltage - resistance * current) / inductance
        current += derivative * dt

    trace.append((0.2, 0.0, current, 0.0, resistance * current))
    return trace


def moonbit_trace() -> list[tuple[float, float, float, float, float]]:
    completed = subprocess.run(
        ["moon", "run", "examples/foc_sim", "--target", "native"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    trace = []
    final_re = re.compile(
        r"^final: id=(?P<id>[-+0-9.eE]+) A  iq=(?P<iq>[-+0-9.eE]+) A"
    )
    for line in completed.stdout.splitlines():
        match = TRACE_RE.match(line)
        if match:
            trace.append(tuple(float(match.group(k)) for k in ("t", "id", "iq", "vd", "vq")))
            continue
        match = final_re.match(line)
        if match:
            current = float(match.group("iq"))
            trace.append((0.2, float(match.group("id")), current, 0.0, 0.5 * current))
    return trace


def main() -> int:
    expected = reference_trace()
    actual = moonbit_trace()
    if len(actual) != len(expected):
        print(f"trace length mismatch: MoonBit={len(actual)}, Python={len(expected)}", file=sys.stderr)
        return 1

    tolerance = 1.0e-10
    worst = 0.0
    for index, (got, want) in enumerate(zip(actual, expected)):
        for field, got_value, want_value in zip(("t", "id", "iq", "vd", "vq"), got, want):
            error = abs(got_value - want_value)
            worst = max(worst, error)
            if not math.isclose(got_value, want_value, rel_tol=tolerance, abs_tol=tolerance):
                print(
                    f"sample {index} {field}: MoonBit={got_value:.17g}, "
                    f"Python={want_value:.17g}, error={error:.3e}",
                    file=sys.stderr,
                )
                return 1

    print(
        "closed-loop reference: PASS "
        f"({len(actual)} samples, max absolute error {worst:.3e})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
