#!/usr/bin/env python3
"""Independent speed-loop and load-step cross-check for ``SpeedDrive``.

This script reimplements the documented discrete PI controllers, simplified
PMSM electrical equations and single-inertia mechanical equation in Python.
It compares the response metrics printed by the MoonBit speed-loop example.
No MoonBit implementation code or generated fixture is imported.
"""

from __future__ import annotations

import math
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASE_RE = re.compile(r"速度环 (?P<hz>[0-9.]+) Hz")
STEP_RE = re.compile(r"进 ±2% 带 (?P<entry>[0-9.]+) s，峰值 (?P<peak>[0-9.]+) rad/s")
LOAD_RE = re.compile(r"最大跌落 (?P<dip>[0-9.]+) rad/s，回到 ±1% 带用时 (?P<recovery>[0-9.]+) s")
TAIL_RE = re.compile(r"转速 (?P<lo>[0-9.]+) ~ (?P<hi>[0-9.]+) rad/s，均值 (?P<mean>[0-9.]+) rad/s，末拍 iq (?P<iq>[0-9.]+) A")


class Pi:
    def __init__(self, kp: float, ki: float, dt: float, limit: float):
        self.kp, self.ki, self.dt = kp, ki, dt
        self.lo, self.hi, self.integral = -limit, limit, 0.0

    def step(self, error: float) -> float:
        increment = self.ki * error * self.dt
        candidate = self.integral + increment
        raw = self.kp * error + candidate
        output = min(self.hi, max(self.lo, raw))
        if not ((raw > self.hi and increment > 0.0) or (raw < self.lo and increment < 0.0)):
            self.integral = candidate
        return output


def vector_limit(d: float, q: float, limit: float) -> tuple[float, float]:
    magnitude = math.hypot(d, q)
    if magnitude <= limit or magnitude == 0.0:
        return d, q
    scale = limit / magnitude
    return d * scale, q * scale


def reference(speed_hz: float) -> dict[str, float]:
    r, ld, lq, flux, pp = 0.5, 0.0008, 0.0012, 0.05, 4
    inertia, damping, vdc, dt = 0.002, 0.0005, 48.0, 1.0e-4
    current_hz, iq_limit, target = 400.0, 8.0, 100.0
    kt = 1.5 * pp * flux
    speed_w = 2.0 * math.pi * speed_hz
    current_w = 2.0 * math.pi * current_hz
    speed = Pi(speed_w * inertia / kt, speed_w * speed_w * inertia / kt / 5.0, dt, iq_limit)
    d_pi = Pi(current_w * ld, current_w * r, dt, vdc / math.sqrt(3.0))
    q_pi = Pi(current_w * lq, current_w * r, dt, vdc / math.sqrt(3.0))
    omega = id_ = iq = 0.0
    first_entry = peak = dip = 0.0
    first_entry_set = False
    dip_at, band_since, recovery = 0, -1, -1.0
    tail: list[float] = []

    for i in range(20000):
        old_omega = omega
        load = 1.0 if i >= 10000 else 0.0
        iq_ref = speed.step(target - old_omega)
        vd_pi = d_pi.step(-id_)
        vq_pi = q_pi.step(iq_ref - iq)
        vd, vq = vector_limit(vd_pi, vq_pi + old_omega * pp * flux, vdc / math.sqrt(3.0))
        omega_e = old_omega * pp
        id_ += (vd - r * id_) / ld * dt
        iq += (vq - r * iq - omega_e * (flux + ld * id_)) / lq * dt
        torque = 1.5 * pp * (flux * iq + (ld - lq) * id_ * iq)
        omega = max(0.0, old_omega + (torque - load - damping * old_omega) / inertia * dt)
        peak = max(peak, old_omega)
        if not first_entry_set and i > 0 and abs(old_omega - target) <= 2.0:
            first_entry, first_entry_set = i * dt, True
        if i >= 10000:
            sag = target - old_omega
            if sag > dip:
                dip, dip_at, band_since, recovery = sag, i, -1, -1.0
            if i > dip_at:
                if abs(old_omega - target) <= 1.0:
                    if band_since < 0:
                        band_since = i
                    elif recovery < 0.0 and i - band_since >= 10:
                        recovery = i * dt - 1.0
                else:
                    band_since = -1
        if i >= 18000:
            tail.append(old_omega)

    return {"entry": first_entry, "peak": peak, "dip": dip, "recovery": recovery,
            "lo": min(tail), "hi": max(tail), "mean": sum(tail) / len(tail), "iq": iq}


def moonbit() -> dict[float, dict[str, float]]:
    run = subprocess.run(["moon", "run", "examples/speed_loop", "--target", "native"],
                         cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8")
    cases: dict[float, dict[str, float]] = {}
    current = None
    for line in run.stdout.splitlines():
        if match := CASE_RE.search(line):
            current = float(match.group("hz")); cases[current] = {}
        elif current is not None and (match := STEP_RE.search(line)):
            cases[current].update((k, float(v)) for k, v in match.groupdict().items())
        elif current is not None and (match := LOAD_RE.search(line)):
            cases[current].update((k, float(v)) for k, v in match.groupdict().items())
        elif current is not None and (match := TAIL_RE.search(line)):
            cases[current].update((k, float(v)) for k, v in match.groupdict().items())
    return cases


def main() -> int:
    actual = moonbit()
    for hz in (40.0, 20.0):
        expected = reference(hz)
        if hz not in actual or set(actual[hz]) != set(expected):
            print(f"missing MoonBit metrics for {hz:g} Hz: {actual.get(hz)}", file=sys.stderr)
            return 1
        for field, want in expected.items():
            got = actual[hz][field]
            if not math.isclose(got, want, rel_tol=0.0, abs_tol=1.1e-4):
                print(f"{hz:g} Hz {field}: MoonBit={got:.6f}, Python={want:.6f}", file=sys.stderr)
                return 1
        print(f"speed/load reference {hz:g} Hz: PASS (8 metrics, tolerance 1.1e-4)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
