"""
game_of_week.py
---------------
Select the best Game of the Week from recent rapid wins.

Scoring:
  - Win: +10
  - Opponent rating diff (per point above yours): +0.1
  - Game length (per move above 15): +0.3
  - Opening variety (different from last GOTW): +2

Usage:
    python game_of_week.py --dry-run    # show top 5 candidates without saving
    python game_of_week.py              # pick best, mark as used, save to output/gotw.json
    python game_of_week.py --days 14    # look back 14 days instead of 30
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from analytics.db import get_db, get_recent_rapid_wins, mark_gotw_used, get_last_gotw_opening
from analytics.coach_selector import opening_family

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def count_moves(pgn: str) -> int:
    """Count full moves from PGN (number of move pairs)."""
    if not pgn:
        return 0
    # Strip clock annotations like {[%clk 0:09:51.4]}
    cleaned = re.sub(r"\{[^}]*\}", "", pgn)
    # Count move number tokens like '1.', '2.', etc.
    move_numbers = re.findall(r"\b\d+\.", cleaned)
    return len(move_numbers) if move_numbers else 0


def normalize_opening(opening: str) -> str:
    """Extract the opening family name."""
    return opening_family(opening) if opening else "Unknown"


def score_game(game: dict, last_opening: str | None) -> tuple[float, list[str]]:
    """
    Score a game for Game of the Week.
    Returns (score, list of reasons).
    """
    score = 0.0
    reasons: list[str] = []

    my_rating = game.get("my_rating") or 0
    opponent_rating = game.get("opponent_rating") or 0
    rating_diff = opponent_rating - my_rating

    pgn = game.get("pgn", "")
    moves = count_moves(pgn)

    opening = normalize_opening(game.get("opening", ""))

    # Win is already filtered, but give base points
    score += 10.0
    reasons.append("Win")

    # Opponent rating diff — higher opponent = better
    if rating_diff > 0:
        bonus = rating_diff * 0.1
        score += bonus
        reasons.append(f"Opponent {rating_diff} points higher (+{bonus:.1f})")
    else:
        reasons.append(f"Opponent {abs(rating_diff)} points lower")

    # Game length — longer = both players played well
    if moves > 15:
        bonus = (moves - 15) * 0.3
        score += bonus
        reasons.append(f"{moves} moves (+{bonus:.1f})")
    else:
        reasons.append(f"{moves} moves (short)")

    # Opening variety — different from last GOTW
    if last_opening and opening != last_opening:
        score += 2.0
        reasons.append(f"New opening: {opening} (+2.0)")
    elif last_opening:
        reasons.append(f"Same opening as last GOTW: {opening}")

    return score, reasons


def extract_my_color(game: dict) -> str:
    """Determine if I played White or Black from the PGN."""
    pgn = game.get("pgn", "")
    account = game.get("account", "").lower()

    # Check PGN headers
    white_match = re.search(r'\[White "([^"]+)"\]', pgn)
    black_match = re.search(r'\[Black "([^"]+)"\]', pgn)

    if white_match and white_match.group(1).lower() == account:
        return "White"
    if black_match and black_match.group(1).lower() == account:
        return "Black"

    # Fallback: check who has the first move advantage
    return "White"


def main():
    parser = argparse.ArgumentParser(description="Select Game of the Week.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show top 5 candidates without saving")
    parser.add_argument("--days", type=int, default=30,
                        help="Look back N days (default: 30)")
    parser.add_argument("--account", default=os.environ.get("CHESS_COM_USERNAME", "").lower(),
                        help="Chess.com/Lichess username (default: CHESS_COM_USERNAME)")
    args = parser.parse_args()
    if not args.account:
        parser.error("set CHESS_COM_USERNAME in .env or pass --account")

    conn = get_db()

    # Get candidates
    candidates = get_recent_rapid_wins(conn, args.account, days=args.days)
    if not candidates:
        print("No rapid wins found in the last", args.days, "days.")
        sys.exit(1)

    # Get last GOTW opening for variety
    last_opening = get_last_gotw_opening(conn, args.account)

    # Score all candidates
    scored = []
    for game in candidates:
        score, reasons = score_game(game, last_opening)
        scored.append((score, reasons, game))

    # Sort by score descending
    scored.sort(key=lambda x: x[0], reverse=True)

    # Show top 5
    print(f"\nTop 5 Game of the Week candidates (last {args.days} days):\n")
    for i, (score, reasons, game) in enumerate(scored[:5], 1):
        opening = normalize_opening(game.get("opening", ""))
        moves = count_moves(game.get("pgn", ""))
        color = extract_my_color(game)
        played_at = (game.get("played_at") or "")[:10]
        my_r = game.get("my_rating") or "?"
        op_r = game.get("opponent_rating") or "?"

        print(f"#{i}  Score {score:.1f}  {color} ({my_r} vs {op_r})  "
              f"{moves} moves  {opening}  {played_at}")
        for r in reasons:
            print(f"     - {r}")
        print()

    if args.dry_run:
        sys.exit(0)

    # Pick the best
    best_score, best_reasons, best_game = scored[0]

    # Save to JSON for post_game_of_week.py
    output = {
        "game_id": best_game["game_id"],
        "source": best_game["source"],
        "account": best_game["account"],
        "opponent": best_game.get("opponent", ""),
        "my_rating": best_game.get("my_rating"),
        "opponent_rating": best_game.get("opponent_rating"),
        "result": best_game["result"],
        "opening": best_game.get("opening", ""),
        "opening_name": normalize_opening(best_game.get("opening", "")),
        "played_at": best_game.get("played_at", ""),
        "pgn": best_game.get("pgn", ""),
        "move_count": count_moves(best_game.get("pgn", "")),
        "color": extract_my_color(best_game),
        "score": best_score,
        "score_reasons": best_reasons,
    }

    output_path = OUTPUT_DIR / "gotw.json"
    output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    # Mark as used
    mark_gotw_used(conn, best_game["game_id"], best_game["account"])

    print(f"\nGame of the Week selected!")
    print(f"  Score: {best_score:.1f}")
    print(f"  {output['color']} ({output['my_rating']} vs {output['opponent_rating']})")
    print(f"  {output['opening_name']} · {output['move_count']} moves")
    print(f"  Saved to: {output_path}")
    print(f"\nNext: python post_game_of_week.py --preview")


if __name__ == "__main__":
    main()
