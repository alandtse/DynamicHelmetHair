#!/usr/bin/env python3
"""Diff the hair-solver numbers in a DynamicHelmetHair.log against a recorded fixture.

Why this exists
---------------
The solver is only observable in game: how many vertices get pushed out of the
helmet, by how much (maxPush), which vertex is the sentinel, how many triangles
the hood trim culls. Those values are deterministic for a given actor + headgear +
settings, so a change in any of them means behaviour changed. Reading them by eye
after every change does not scale, and a silent drift in the hood cull is exactly
the kind of regression that ships unnoticed.

The log lines are emitted only when bDebugLogging = true
(Data/SKSE/Plugins/DynamicHelmetHair.ini); there is no runtime toggle, so the
game must be restarted after flipping it.

Usage
-----
    # diff against the fixture, exit 1 on any drift
    python tests/check_solver_baseline.py

    # explicit paths
    python tests/check_solver_baseline.py --log path/to/DynamicHelmetHair.log \
        --fixture tests/fixtures/solver_baseline.json

    # print what the log currently contains, no comparison
    python tests/check_solver_baseline.py --dump

    # re-bless the fixture from this log (only after confirming the drift is intended)
    python tests/check_solver_baseline.py --update

Exit codes: 0 = match (or nothing to compare), 1 = drift, 2 = bad input.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

# --- field tolerances -------------------------------------------------------
# maxPush / cut planes are float32 in the solver, so compare with a small
# absolute tolerance rather than exact text. Integer counts must match exactly.
FLOAT_TOL = 0.002
FLOAT_FIELDS = {
    "maxPush",
    "margin",
    "aabb_min_x", "aabb_min_y", "aabb_min_z",
    "aabb_max_x", "aabb_max_y", "aabb_max_z",
    "cutBottomZ", "cutBackY", "cutBackZ", "cutFarBackY",
    "skull_origin_x", "skull_origin_y", "skull_origin_z",
}

# Relative to the resolved Documents folder, in preference order.
LOG_CANDIDATES = [
    Path("My Games/Skyrim VR/SKSE/DynamicHelmetHair.log"),
    Path("My Games/Skyrim Special Edition/SKSE/DynamicHelmetHair.log"),
]


def _documents_dir() -> Path:
    """Resolve the real Documents folder.

    Documents is frequently redirected to another drive, in which case
    ~/Documents exists but is stale or empty. On Windows the authoritative path
    is the shell-folder registry value, so prefer it over the naive guess.
    """
    if sys.platform == "win32":
        try:
            import winreg

            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                value, _ = winreg.QueryValueEx(k, "Personal")
            # The stored value may contain unexpanded variables such as %USERPROFILE%.
            return Path(os.path.expandvars(value))
        except OSError:
            pass
    return Path(os.path.expanduser("~")) / "Documents"


def find_log() -> Path | None:
    """Return the first existing DynamicHelmetHair.log in a known location."""
    base = _documents_dir()
    for rel in LOG_CANDIDATES:
        candidate = base / rel
        if candidate.is_file():
            return candidate
    return None


TS = r"^\[[\d\-: .]+\]\s+\[\w+\]\s*"

RE_SOLVE = re.compile(
    TS + r"\[HairSolver\] Actor 0x([0-9A-Fa-f]+) Helmet '([^']*)' totalTris=(\d+) "
    r"hood=(true|false) \(pre=(true|false) drape=(true|false) mode=(\d+)\) "
    r"headBoneSpaceAABB min=\(([-\d.]+), ([-\d.]+), ([-\d.]+)\) "
    r"max=\(([-\d.]+), ([-\d.]+), ([-\d.]+)\)"
)

RE_SKULL = re.compile(
    TS + r"\[HairSolver\] Skull origin O=\(([-\d.]+), ([-\d.]+), ([-\d.]+)\) "
    r"from '([^']*)' headTris=(\d+)"
)

RE_PUSH = re.compile(
    TS + r"\[HairSolver\] '([^']*)': pushed (\d+)/(\d+) verts "
    r"\(feathered=(\d+) skullClamped=(\d+)\) \| margin=([-\d.]+) \(smp=(true|false)\) "
    r"\| maxPush=([-\d.]+) \| sentinelIdx=(\d+) \| active=(true|false)"
)

RE_TRIM_SHAPE = re.compile(
    TS + r"\[HairSolver:HoodTrim\] '([^']*)': culled (\d+)/(\d+) tris \| swappedIBs=(\d+)"
)

RE_TRIM_SUM = re.compile(
    TS + r"\[HairSolver:HoodTrim\] Summary: culled (\d+)/(\d+) tris across (\d+) swapped IB\(s\) "
    r"\(cutBottomZ=([-\d.]+), cutBackY=([-\d.]+), cutBackZ=([-\d.]+), cutFarBackY=([-\d.]+)\)"
)

RE_SOLVE_MS = re.compile(TS + r"\[HairSolver\] Solve complete in ([\d.]+) ms")

# A case is "complete" when the solver both detected the helmet and pushed at
# least one hair shape; partial blocks (e.g. an aborted 3D attach) are skipped.
BOOL_FIELDS = {"hood", "pre", "drape", "smp", "active"}

# Volatile fields: they legitimately change between runs (timing depends on the
# machine and load) and are recorded for information only. Never diffed, never
# written to the fixture.
VOLATILE_FIELDS = {"solve_ms"}

# Fixture-side bookkeeping keys that are never part of the comparison.
META_FIELDS = {"occurrence", "notes"}


def _typed(key: str, raw):
    """Coerce a captured value to the type the fixture stores."""
    if key in BOOL_FIELDS:
        return raw == "true"
    if key in FLOAT_FIELDS:
        return round(float(raw), 3)
    return int(raw)


def parse_log(text: str) -> list[dict]:
    """Return every complete solver case, in log order."""
    cases: list[dict] = []
    cur: dict | None = None

    for line in text.splitlines():
        m = RE_SOLVE.search(line)
        if m:
            cur = {
                "actor": m.group(1).upper().zfill(8),
                "helmet": m.group(2),
                "totalTris": int(m.group(3)),
                "hood": m.group(4) == "true",
                "pre": m.group(5) == "true",
                "drape": m.group(6) == "true",
                "mode": int(m.group(7)),
                "aabb_min_x": round(float(m.group(8)), 3),
                "aabb_min_y": round(float(m.group(9)), 3),
                "aabb_min_z": round(float(m.group(10)), 3),
                "aabb_max_x": round(float(m.group(11)), 3),
                "aabb_max_y": round(float(m.group(12)), 3),
                "aabb_max_z": round(float(m.group(13)), 3),
                "shapes": {},
                "trim_summary": None,
                "solve_ms": None,
            }
            cases.append(cur)
            continue

        if cur is None:
            continue

        m = RE_PUSH.search(line)
        if m:
            cur["shapes"][m.group(1)] = {
                "pushed": int(m.group(2)),
                "verts": int(m.group(3)),
                "feathered": int(m.group(4)),
                "skullClamped": int(m.group(5)),
                "margin": round(float(m.group(6)), 3),
                "smp": m.group(7) == "true",
                "maxPush": round(float(m.group(8)), 3),
                "sentinelIdx": int(m.group(9)),
                "active": m.group(10) == "true",
                "trim_culled": None,
                "trim_tris": None,
                "trim_swappedIBs": None,
            }
            continue

        m = RE_SKULL.search(line)
        if m:
            cur["skull_origin_x"] = round(float(m.group(1)), 3)
            cur["skull_origin_y"] = round(float(m.group(2)), 3)
            cur["skull_origin_z"] = round(float(m.group(3)), 3)
            cur["skull_source"] = m.group(4)
            cur["skull_headTris"] = int(m.group(5))
            continue

        m = RE_TRIM_SHAPE.search(line)
        if m:
            shape = cur["shapes"].get(m.group(1))
            if shape is not None:
                shape["trim_culled"] = int(m.group(2))
                shape["trim_tris"] = int(m.group(3))
                shape["trim_swappedIBs"] = int(m.group(4))
            continue

        m = RE_TRIM_SUM.search(line)
        if m:
            cur["trim_summary"] = {
                "culled": int(m.group(1)),
                "tris": int(m.group(2)),
                "swappedIBs": int(m.group(3)),
                "cutBottomZ": round(float(m.group(4)), 3),
                "cutBackY": round(float(m.group(5)), 3),
                "cutBackZ": round(float(m.group(6)), 3),
                "cutFarBackY": round(float(m.group(7)), 3),
            }
            continue

        m = RE_SOLVE_MS.search(line)
        if m:
            cur["solve_ms"] = round(float(m.group(1)), 2)

    return [c for c in cases if c["shapes"]]


def select(cases: list[dict], helmet: str, occurrence: str) -> dict | None:
    """Pick the case to compare: last (default) or first occurrence for that helmet."""
    matches = [c for c in cases if c["helmet"] == helmet]
    if not matches:
        return None
    return matches[-1] if occurrence == "last" else matches[0]


def _cmp(path: str, want, got, diffs: list[str]) -> None:
    if want is None and got is None:
        return
    if isinstance(want, float) and isinstance(got, (int, float)):
        if abs(float(want) - float(got)) > FLOAT_TOL:
            diffs.append(f"{path}: fixture={want} log={got}")
        return
    if want != got:
        diffs.append(f"{path}: fixture={want!r} log={got!r}")


def compare(actual: dict, expected: dict) -> list[str]:
    """Return a list of human-readable differences (empty means a match)."""
    diffs: list[str] = []
    for key, want in expected.items():
        if key in ("shapes", *VOLATILE_FIELDS, *META_FIELDS):
            continue
        _cmp(key, want, actual.get(key), diffs)

    for shape_name, want_shape in (expected.get("shapes") or {}).items():
        got_shape = (actual.get("shapes") or {}).get(shape_name)
        if got_shape is None:
            diffs.append(f"shapes.{shape_name}: missing from log")
            continue
        for key, want in want_shape.items():
            if key in VOLATILE_FIELDS:
                continue
            _cmp(f"shapes.{shape_name}.{key}", want, got_shape.get(key), diffs)

    want_trim = expected.get("trim_summary")
    if want_trim is not None:
        got_trim = actual.get("trim_summary")
        if got_trim is None:
            diffs.append("trim_summary: no HoodTrim summary in log")
        else:
            for key, want in want_trim.items():
                if key in VOLATILE_FIELDS:
                    continue
                _cmp(f"trim_summary.{key}", want, got_trim.get(key), diffs)

    return diffs


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", type=Path, help="DynamicHelmetHair.log to read (auto-detected if omitted)")
    ap.add_argument("--fixture", type=Path,
                    default=Path(__file__).parent / "fixtures" / "solver_baseline.json",
                    help="expected-values JSON (default: tests/fixtures/solver_baseline.json)")
    ap.add_argument("--dump", action="store_true", help="print parsed cases and exit")
    ap.add_argument("--update", action="store_true", help="rewrite the fixture from this log")
    args = ap.parse_args(argv)

    log_path = args.log
    if log_path is None:
        log_path = find_log()
        if log_path is None:
            print(
                "error: no DynamicHelmetHair.log found; pass --log\n"
                f"       searched under: {_documents_dir() / 'My Games'}",
                file=sys.stderr,
            )
            return 2

    if not log_path.is_file():
        print(f"error: log not found: {log_path}", file=sys.stderr)
        return 2

    text = log_path.read_text(encoding="utf-8", errors="replace")
    cases = parse_log(text)

    if not cases:
        print(
            f"error: no complete [HairSolver] blocks in {log_path}\n"
            "hint: set bDebugLogging = true in Data/SKSE/Plugins/DynamicHelmetHair.ini, "
            "restart the game, equip the baseline headgear, then re-run.",
            file=sys.stderr,
        )
        return 2

    if args.dump:
        print(json.dumps(cases, indent=2))
        return 0

    fixture = json.loads(args.fixture.read_text(encoding="utf-8")) if args.fixture.is_file() else {"cases": []}

    if args.update:
        cases_out = []
        for want in fixture.get("cases", []):
            got = select(cases, want["helmet"], want.get("occurrence", "last"))
            if got is None:
                print(f"warning: {want['helmet']!r} not in log; keeping fixture entry", file=sys.stderr)
                cases_out.append(want)
                continue
            merged = {k: v for k, v in got.items() if k not in VOLATILE_FIELDS}
            merged["shapes"] = {
                name: {sk: sv for sk, sv in shape.items() if sk not in VOLATILE_FIELDS}
                for name, shape in got["shapes"].items()
            }
            merged["occurrence"] = want.get("occurrence", "last")
            merged["notes"] = want.get("notes", "")
            cases_out.append(merged)
        fixture["cases"] = cases_out
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        args.fixture.write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
        print(f"updated {args.fixture} ({len(cases_out)} case(s))")
        return 0

    failures = 0
    checked = 0
    total = len(fixture.get("cases", []))
    for want in fixture.get("cases", []):
        helmet = want["helmet"]
        got = select(cases, helmet, want.get("occurrence", "last"))
        if got is None:
            print(f"MISSING  {helmet!r}: fixture has it, log does not")
            failures += 1
            continue

        diffs = compare(got, want)
        checked += 1
        if diffs:
            failures += 1
            print(f"DRIFT    {helmet!r}")
            for d in diffs:
                print(f"           {d}")
        else:
            print(f"ok       {helmet!r}")

    if checked == 0 and not failures:
        print("warning: fixture has no cases to check", file=sys.stderr)
        return 2

    print()
    if failures:
        print(f"{failures} of {total} case(s) drifted from {args.fixture.name}")
        return 1
    print(f"all {checked} case(s) match {args.fixture.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
