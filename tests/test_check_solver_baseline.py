#!/usr/bin/env python3
"""Self-test for check_solver_baseline: proves the checker actually catches drift.

Why this matters
----------------
A regression checker that always passes is worse than none, because it manufactures
confidence. This test feeds the parser synthetic logs with known mutations and
asserts each one is caught, plus the negative case (cosmetic churn must not fail).

Runs offline: no game, no log file, no fixture from disk.

Usage:  python tests/test_check_solver_baseline.py
Exit:   0 = all good, 1 = the checker is broken.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import check_solver_baseline as checker  # noqa: E402

TS = "[2026-12-03 23:24:05.128] [info]   "

BASE_LOG = "\n".join(
    [
        TS + "[HairSolver] Actor 0x00000014 Helmet 'Iron Helmet' totalTris=1326 "
        "hood=false (pre=false drape=false mode=1) headBoneSpaceAABB "
        "min=(-13.58, -10.32, -5.46) max=(13.55, 13.13, 13.52)",
        TS + "[HairSolver] Skull origin O=(-0.007, 2.803, 1.375) "
        "from 'MaleHeadNord' headTris=1694",
        TS + "[HairSolver] 'HairFemaleNord18': pushed 862/1756 verts "
        "(feathered=28 skullClamped=146) | margin=0.45 (smp=false) | "
        "maxPush=3.192 | sentinelIdx=718 | active=true",
        TS + "[HairSolver] 'HairLineFemaleNord18': pushed 150/255 verts "
        "(feathered=0 skullClamped=32) | margin=0.45 (smp=false) | "
        "maxPush=2.421 | sentinelIdx=54 | active=true",
        TS + "[HairSolver] Solve complete in 4.27 ms",
        "",
        TS + "[HairSolver] Actor 0x00000014 Helmet 'Novice Hood' totalTris=744 "
        "hood=true (pre=true drape=true mode=1) headBoneSpaceAABB "
        "min=(-12.72, -12.64, -19.68) max=(12.67, 12.94, 12.26)",
        TS + "[HairSolver] 'HairFemaleNord18': pushed 1682/1756 verts "
        "(feathered=0 skullClamped=78) | margin=0.45 (smp=false) | "
        "maxPush=9.357 | sentinelIdx=221 | active=true",
        TS + "[HairSolver] 'HairLineFemaleNord18': pushed 247/255 verts "
        "(feathered=0 skullClamped=7) | margin=0.45 (smp=false) | "
        "maxPush=6.881 | sentinelIdx=7 | active=true",
        TS + "[HairSolver:HoodTrim] 'HairFemaleNord18': culled 1302/2412 tris | swappedIBs=2",
        TS + "[HairSolver:HoodTrim] 'HairLineFemaleNord18': culled 183/378 tris | swappedIBs=2",
        TS + "[HairSolver:HoodTrim] Summary: culled 1485/2790 tris across 4 swapped IB(s) "
        "(cutBottomZ=-6.62, cutBackY=1.30, cutBackZ=-0.12, cutFarBackY=-3.20)",
        TS + "[HairSolver] Solve complete in 4.25 ms",
        "",
    ]
)


def build_fixture() -> dict:
    """Turn the pristine log into the same shape --update would write."""
    cases = checker.parse_log(BASE_LOG)
    out = []
    for case in cases:
        entry = {k: v for k, v in case.items() if k not in checker.VOLATILE_FIELDS}
        entry["shapes"] = {
            name: {k: v for k, v in shape.items() if k not in checker.VOLATILE_FIELDS}
            for name, shape in case["shapes"].items()
        }
        entry["occurrence"] = "last"
        entry["notes"] = ""
        out.append(entry)
    return {"cases": out}


FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}{': ' + detail if detail else ''}")
        FAILURES.append(label)


def diff_for(log_text: str, fixture: dict) -> list[str]:
    cases = checker.parse_log(log_text)
    problems: list[str] = []
    for want in fixture["cases"]:
        got = checker.select(cases, want["helmet"], want.get("occurrence", "last"))
        if got is None:
            problems.append(f"missing:{want['helmet']}")
            continue
        problems.extend(checker.compare(got, want))
    return problems


def main() -> int:
    fixture = build_fixture()

    print("parsing")
    check("found two cases", len(fixture["cases"]) == 2, str(len(fixture["cases"])))
    check(
        "shape names parsed",
        list(fixture["cases"][0]["shapes"]) == ["HairFemaleNord18", "HairLineFemaleNord18"],
        str(list(fixture["cases"][0]["shapes"])),
    )
    check("hood flags parsed", fixture["cases"][1]["hood"] is True)
    check("trim summary parsed", fixture["cases"][1]["trim_summary"] is not None)
    check(
        "trim total correct",
        fixture["cases"][1]["trim_summary"]["culled"] == 1485,
        str(fixture["cases"][1]["trim_summary"]),
    )
    check("solve_ms excluded from fixture", "solve_ms" not in fixture["cases"][0])

    print("clean log")
    check("pristine log matches fixture", diff_for(BASE_LOG, fixture) == [])

    print("cosmetic churn must NOT fail")
    churn = BASE_LOG.replace("Solve complete in 4.27", "Solve complete in 88.1")
    churn = churn.replace("maxPush=3.192", "maxPush=3.193")
    check("timing + float noise within tolerance passes", diff_for(churn, fixture) == [])

    print("real drift must fail")
    mutations = {
        "pushed vertex count": ("pushed 862/1756", "pushed 861/1756"),
        "vertex total": ("pushed 862/1756", "pushed 862/1666"),
        "feathered count": ("feathered=28", "feathered=30"),
        "skullClamped count": ("skullClamped=146", "skullClamped=140"),
        "maxPush beyond tolerance": ("maxPush=9.357", "maxPush=9.401"),
        "sentinelIdx": ("sentinelIdx=718", "sentinelIdx=719"),
        "active flag": ("active=true", "active=false"),
        "hood detection": ("hood=false", "hood=true"),
        "mode": ("mode=1)", "mode=0)"),
        "aabb": ("-13.58, -10.32", "-13.58, -10.31"),
        "per-shape trim": ("culled 1302/2412", "culled 1300/2412"),
        "trim total": ("culled 1485/2790", "culled 1483/2790"),
        "swapped IBs": ("across 4 swapped", "across 3 swapped"),
        "cut plane": ("cutBottomZ=-6.62", "cutBottomZ=-6.10"),
        "skull origin": ("O=(-0.007, 2.803", "O=(-0.007, 2.811"),
    }
    for label, (old, new) in mutations.items():
        assert old in BASE_LOG, f"mutation anchor not found: {old!r}"
        problems = diff_for(BASE_LOG.replace(old, new), fixture)
        check(f"detects {label}", problems != [])

    print("structural cases")
    hood_removed = "\n".join(line for line in BASE_LOG.splitlines() if "Novice Hood" not in line)
    problems = diff_for(hood_removed, fixture)
    check(
        "reports missing helmet case",
        any(p.startswith("missing:") for p in problems),
        str(problems[:3]),
    )
    blocks_only = "\n".join(BASE_LOG.splitlines()[:1])
    check(
        "incomplete block yields no case",
        checker.parse_log(blocks_only) == [],
        str(checker.parse_log(blocks_only)),
    )
    with_vr_prefix = BASE_LOG.replace("0x00000014", "0xFF00086C")
    check(
        "ff-prefixed actor id parses",
        checker.parse_log(with_vr_prefix)[0]["actor"] == "FF00086C",
        checker.parse_log(with_vr_prefix)[0]["actor"],
    )

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED - the regression checker is not trustworthy")
        return 1
    print("all self-tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
