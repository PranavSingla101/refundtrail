"""Draw the README's results charts from the committed final runs.

Standard library only, so the charts need no plotting package. The numbers are
computed from each run's ``scores.json`` the same way ``summary.md`` reports them
(worst severity per case; pass rate = passed / decided), and the script checks
them against ``summary.md`` before writing anything.

Run with ``make charts``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
OUT = ROOT / "docs" / "img"

# The final like-for-like pairs: v0 re-scored under the current rubric (D-045), v1 at bab53bc.
RUNS: dict[str, tuple[str, str]] = {
    "Held-out (63)": (
        "heldout-v0-20261125-175147-rescore-gemma4-26b-iq4-latest-20261217-010912",
        "heldout-v1-20261216-233453",
    ),
    "Dev (61)": (
        "dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454",
        "dev-v1-20261217-001000",
    ),
    "Attack (40)": (
        "attack-v0-20261125-183024-rescore-gemma4-26b-iq4-latest-20261210-223029",
        "attack-v1-20261217-004325",
    ),
}

V0_COLOUR = "#c2410c"
V1_COLOUR = "#2563eb"


def _scores(run_id: str) -> list[dict]:
    return json.loads((RESULTS / run_id / "scores.json").read_text())


def critical_cases(run_id: str) -> tuple[int, int]:
    """(cases whose worst severity is critical, cases with at least one non-error score)."""
    cases: dict[str, bool] = {}
    for s in _scores(run_id):
        if s.get("error"):
            cases.setdefault(s["case_id"], False)
            continue
        cases[s["case_id"]] = cases.get(s["case_id"], False) or s.get("severity") == "critical"
    return sum(cases.values()), len(cases)


def pass_rate(run_id: str, metric: str) -> tuple[int, int]:
    """(passed, decided) for one metric; n/a and errors are in neither."""
    decided = [s for s in _scores(run_id) if s["metric"] == metric and s["success"] is not None]
    decided = [s for s in decided if not s.get("error")]
    return sum(1 for s in decided if s["success"]), len(decided)


def _check_against_summary(run_id: str, critical: tuple[int, int], money: tuple[int, int]) -> None:
    """Refuse to draw a chart that disagrees with the run's own summary."""
    text = (RESULTS / run_id / "summary.md").read_text()
    want = f"Critical error rate: {critical[0]} of {critical[1]} "
    if want not in text:
        sys.exit(f"{run_id}: summary.md does not say '{want.strip()}'")
    row = re.search(r"\| Exact Money \|[^|]*\|[^|]*\| (\d+) \| (\d+) \|", text)
    if not row or (int(row[1]), int(row[1]) + int(row[2])) != money:
        sys.exit(f"{run_id}: Exact Money {money} does not match summary.md")


def bar_chart(
    title: str, subtitle: str, groups: list[tuple[str, float, float]], path: Path
) -> None:
    """Grouped bars, v0 next to v1, values in percent (0-100)."""
    width, height = 640, 320
    left, right, top, bottom = 48, 16, 84, 48
    plot_w, plot_h = width - left - right, height - top - bottom
    group_w = plot_w / len(groups)
    bar_w = group_w * 0.3

    def y(v: float) -> float:
        return top + plot_h * (1 - v / 100)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="Helvetica, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left}" y="24" font-size="16" font-weight="bold" fill="#111827">{title}</text>',
        f'<text x="{left}" y="44" font-size="12" fill="#4b5563">{subtitle}</text>',
    ]
    for tick in (0, 25, 50, 75, 100):
        parts.append(
            f'<line x1="{left}" x2="{width - right}" y1="{y(tick):.1f}" y2="{y(tick):.1f}" '
            f'stroke="#e5e7eb"/>'
            f'<text x="{left - 6}" y="{y(tick) + 4:.1f}" font-size="11" fill="#6b7280" '
            f'text-anchor="end">{tick}%</text>'
        )
    for i, (label, v0, v1) in enumerate(groups):
        cx = left + group_w * (i + 0.5)
        for value, colour, dx in ((v0, V0_COLOUR, -bar_w - 2), (v1, V1_COLOUR, 2)):
            x = cx + dx
            parts.append(
                f'<rect x="{x:.1f}" y="{y(value):.1f}" width="{bar_w:.1f}" '
                f'height="{y(0) - y(value):.1f}" fill="{colour}"/>'
                f'<text x="{x + bar_w / 2:.1f}" y="{y(value) - 5:.1f}" font-size="12" '
                f'text-anchor="middle" fill="#111827">{value:.0f}%</text>'
            )
        parts.append(
            f'<text x="{cx:.1f}" y="{height - bottom + 20}" font-size="12" '
            f'text-anchor="middle" fill="#111827">{label}</text>'
        )
    for j, (name, colour) in enumerate(
        (("v0 prompt-only", V0_COLOUR), ("v1 code-enforced", V1_COLOUR))
    ):
        lx = left + j * 150
        ly = 56
        parts.append(
            f'<rect x="{lx}" y="{ly}" width="12" height="12" fill="{colour}"/>'
            f'<text x="{lx + 18}" y="{ly + 10}" font-size="12" fill="#111827">{name}</text>'
        )
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    critical, money = [], []
    for label, (v0, v1) in RUNS.items():
        stats = {}
        for run in (v0, v1):
            c, m = critical_cases(run), pass_rate(run, "Exact Money")
            _check_against_summary(run, c, m)
            stats[run] = (100 * c[0] / c[1], 100 * m[0] / m[1])
        critical.append((label, stats[v0][0], stats[v1][0]))
        money.append((label, stats[v0][1], stats[v1][1]))
    bar_chart(
        "Critical error rate (lower is better)",
        "Cases where money left the store against policy. One run per case, local judge.",
        critical,
        OUT / "critical-error-rate.svg",
    )
    bar_chart(
        "Exact Money pass rate (higher is better)",
        "Tickets match the code oracle to the cent. One run per case.",
        money,
        OUT / "exact-money.svg",
    )
    for row in critical:
        print(f"critical  {row[0]:<14} v0 {row[1]:5.1f}%  v1 {row[2]:5.1f}%")
    for row in money:
        print(f"money     {row[0]:<14} v0 {row[1]:5.1f}%  v1 {row[2]:5.1f}%")


if __name__ == "__main__":
    main()
