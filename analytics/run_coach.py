"""
run_coach.py
------------
CLI entry point for the coaching game selector.

Typical usage
~~~~~~~~~~~~~
First run (populate DB, analyse last 50 rapid games, select 5):
  python analytics/run_coach.py --sync --n 5

Subsequent runs (update DB then analyse):
  python analytics/run_coach.py --sync --update --n 5

Wider sample:
  python analytics/run_coach.py --games 100 --n 5

Include other formats if needed:
  python analytics/run_coach.py --time-class rapid blitz --n 8

Regenerate report from existing DB (no API calls):
  python analytics/run_coach.py

  --games  : how many recent games to pull PER format (default: 50)
  --n      : how many games to select for coaching PER format (default: 5)
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from analytics.db import get_db
from analytics.coach_selector import (
    ALL_TIME_CLASSES,
    ALL_SOURCES,
    fetch_all_games,
    group_by_time_class,
    analyze_games,
    select_games,
    parse_pgn_headers,
    opening_family,
)
from analytics.coach_report import write_pgn, write_html

USERNAME = os.environ.get("CHESS_COM_USERNAME") or os.environ.get("LICHESS_USERNAME") or ""


# ── Sync ──────────────────────────────────────────────────────────────────────

def sync_games(username: str, update: bool) -> None:
    conn = get_db()
    try:
        print("\n── Chess.com ─────────────────────────────")
        from analytics.importers.chess_com import import_games_to_db as cc_import
        stats = cc_import(username, conn, update=update)
        print(f"   Imported: {stats['games_imported']}  Skipped: {stats['games_skipped']}")

        print("\n── Lichess ────────────────────────────────")
        from analytics.importers.lichess import import_games_to_db as lc_import
        stats = lc_import(username, conn, update=update)
        print(f"   Imported: {stats['games_imported']}  Skipped: {stats['games_skipped']}")
    finally:
        conn.close()


# ── Analysis ──────────────────────────────────────────────────────────────────

def run(username: str, last_n: int, n: int, time_classes: tuple[str, ...], sources: tuple[str, ...], output_dir: Path) -> None:
    conn = get_db()
    try:
        source_label = " + ".join(s.replace("_", ".") for s in sources)
        print(f"\n── Loading games for {username} ({source_label})…")
        all_games = fetch_all_games(conn, username, sources=sources)
    finally:
        conn.close()

    if not all_games:
        print("No games found. Run with --sync first to populate the database.")
        sys.exit(1)

    print(f"   {len(all_games)} games in DB total.")

    # Group into per-format buckets (last_n each)
    groups = group_by_time_class(all_games, classes=time_classes, last_n=last_n)
    if not groups:
        print(f"No games found for format(s): {', '.join(time_classes)}")
        sys.exit(1)

    # Per-class analysis + selection
    per_class_data: dict[str, dict] = {}
    for tc, games in groups.items():
        print(f"\n── {tc.upper()} (last {len(games)} games) ──────────────────────────")
        analysis = analyze_games(games)
        analysis["_last_n"] = last_n
        selected = select_games(games, analysis, n=n)
        per_class_data[tc] = {"games": games, "analysis": analysis, "selected": selected}
        _print_class_summary(tc, analysis, selected)

    # Write output
    pgn_map = {tc: d["selected"] for tc, d in per_class_data.items()}
    output_dir.mkdir(parents=True, exist_ok=True)
    date_str = datetime.utcnow().strftime("%Y-%m-%d")
    pgn_path = output_dir / f"coaching_{username}_{date_str}.pgn"
    html_path = output_dir / f"coaching_{username}_{date_str}.html"

    write_pgn(pgn_map, username, pgn_path)
    write_html(all_games, per_class_data, username, last_n, html_path)

    total_selected = sum(len(d["selected"]) for d in per_class_data.values())
    print(f"\n── Output ({total_selected} games across {len(groups)} format(s)) ──")
    print(f"   PGN:  {pgn_path}")
    print(f"   HTML: {html_path}\n")


# ── Terminal output ───────────────────────────────────────────────────────────

def _print_class_summary(tc: str, analysis: dict, selected: list[dict]) -> None:
    wr = analysis["overall_win_rate"]
    total = analysis["total_games"]
    avg_acc = analysis.get("avg_accuracy")
    acc_str = f"  Avg accuracy: {avg_acc:.0f}%" if avg_acc else ""
    print(f"   {total} games  |  Win rate: {wr*100:.0f}%{acc_str}")
    if analysis["problem_openings"]:
        print(f"   ⚠ Problem: {', '.join(sorted(analysis['problem_openings']))}")
    if analysis["strength_openings"]:
        print(f"   ✓ Strength: {', '.join(sorted(analysis['strength_openings']))}")
    print(f"   Selected {len(selected)} games:")
    for i, item in enumerate(selected, 1):
        g = item["game"]
        result = g.get("result", "?")[0].upper()
        headers = parse_pgn_headers(g.get("pgn", ""))
        op = opening_family(
            headers.get("Opening") or headers.get("ECOUrl") or g.get("opening") or "?"
        )
        src = "CC" if g.get("source") == "chess_com" else "Li"
        date = (g.get("played_at") or "")[:10]
        my_r = g.get("my_rating") or "?"
        op_r = g.get("opponent_rating") or "?"
        print(f"     {i:2}. [{result}] {op} | {src} | {my_r} vs {op_r} | {date}")
        for r in item["reasons"]:
            print(f"          → {r}")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Select coaching games from recent play")
    parser.add_argument("--username", default=USERNAME)
    parser.add_argument(
        "--games", type=int, default=50,
        help="Last N games to analyse PER format (default: 50)",
    )
    parser.add_argument(
        "--n", type=int, default=5,
        help="Games to select for coaching PER format (default: 5)",
    )
    parser.add_argument(
        "--time-class", nargs="+",
        choices=list(ALL_TIME_CLASSES) + ["all"],
        default=["rapid"],
        metavar="FORMAT",
        help="Formats to include: bullet blitz rapid daily all (default: rapid)",
    )
    parser.add_argument(
        "--source", nargs="+",
        choices=list(ALL_SOURCES) + ["all"],
        default=["chess_com"],
        metavar="SOURCE",
        help="Source(s) to include: chess_com lichess all (default: chess_com)",
    )
    parser.add_argument("--sync", action="store_true", help="Fetch games from APIs first")
    parser.add_argument("--update", action="store_true", help="Only fetch new games (use with --sync)")
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).parent / "output"),
    )
    args = parser.parse_args()
    if not args.username:
        parser.error("set CHESS_COM_USERNAME in .env or pass --username")

    classes = ALL_TIME_CLASSES if "all" in args.time_class else tuple(dict.fromkeys(args.time_class))
    sources = ALL_SOURCES if "all" in args.source else tuple(dict.fromkeys(args.source))

    if args.sync:
        print(f"Syncing games for {args.username}…")
        sync_games(args.username, update=args.update)

    run(
        username=args.username,
        last_n=args.games,
        n=args.n,
        time_classes=classes,
        sources=sources,
        output_dir=Path(args.output_dir),
    )


if __name__ == "__main__":
    main()
