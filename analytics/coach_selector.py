"""
coach_selector.py
-----------------
Analyse the last N weeks of games and select 10-15 instructive examples
for a coaching session.

Scoring philosophy
~~~~~~~~~~~~~~~~~~
Each game gets a floating-point "coaching value" score built from:
  - Opening pattern signals (problem/strength openings identified from win-rate)
  - Accuracy outliers (Chess.com headers; Lichess skipped)
  - Rating-upset signals (loss vs weaker, win vs much stronger)
  - Game-length filter (very short blowouts are rarely instructive)
  - Recency bonus (last 2 weeks weighted slightly higher)

The final selection is a greedy pick that enforces diversity:
  - ≤ 2 games from the same opening family
  - Roughly balanced wins and losses
"""

import re
from datetime import datetime, timedelta, timezone


# ── PGN utilities ────────────────────────────────────────────────────────────

def parse_pgn_headers(pgn: str) -> dict:
    """Return {header_key: value} from a PGN string."""
    if not pgn:
        return {}
    return {m.group(1): m.group(2) for m in re.finditer(r'\[(\w+)\s+"([^"]*)"\]', pgn)}


def get_my_color(game: dict, headers: dict) -> str | None:
    """Return 'white' or 'black', or None if indeterminate."""
    username = game["account"].lower()
    if headers.get("White", "").lower() == username:
        return "white"
    if headers.get("Black", "").lower() == username:
        return "black"
    return None


def get_my_accuracy(game: dict, headers: dict) -> float | None:
    """Return Chess.com accuracy for the user's colour, or None."""
    if game["source"] != "chess_com":
        return None
    color = get_my_color(game, headers)
    key = {"white": "WhiteAccuracy", "black": "BlackAccuracy"}.get(color or "")
    if not key:
        return None
    try:
        return float(headers[key])
    except (KeyError, ValueError, TypeError):
        return None


def opening_family(opening_str: str) -> str:
    """Normalise an opening to its top-level family ('Sicilian Defense').

    Chess.com stores the ECO URL (https://www.chess.com/openings/Sicilian-Defense-Najdorf)
    rather than a human name, so we parse that case specially.
    """
    if not opening_str:
        return "Unknown"
    if opening_str.startswith("http"):
        # e.g. https://www.chess.com/openings/Sicilian-Defense-Najdorf-Variation
        slug = opening_str.rstrip("/").split("/")[-1]
        # Take everything up to the first '-' after the main opening name
        # heuristic: split on '-' and join until we hit a word that's a
        # known variation indicator (or just take first 3-4 words)
        parts = slug.split("-")
        # Reunite until we exceed 3 words or hit a secondary name marker
        name_parts = []
        for p in parts:
            name_parts.append(p.replace("_", " ").title())
            if len(name_parts) >= 3:
                break
        return " ".join(name_parts)
    return opening_str.split(":")[0].strip()


def move_count_from_pgn(pgn: str) -> int:
    """Estimate full-move count by counting move-number tokens like '12.'."""
    if not pgn:
        return 0
    return len(re.findall(r"\b\d+\.", pgn))


# ── Game fetching ────────────────────────────────────────────────────────────

ALL_TIME_CLASSES = ("bullet", "blitz", "rapid", "daily")


ALL_SOURCES = ("chess_com", "lichess")


def fetch_all_games(conn, username: str, sources: tuple[str, ...] = ALL_SOURCES) -> list[dict]:
    """Return ALL stored games for *username*, newest first, filtered by source(s)."""
    placeholders = ",".join("?" * len(sources))
    rows = conn.execute(
        f"SELECT * FROM games WHERE account = ? AND source IN ({placeholders}) ORDER BY played_at DESC",
        (username.lower(), *sources),
    ).fetchall()
    return [dict(r) for r in rows]


def group_by_time_class(
    games: list[dict],
    classes: tuple[str, ...] = ALL_TIME_CLASSES,
    last_n: int = 50,
) -> dict[str, list[dict]]:
    """
    Partition *games* by time_class, take the *last_n* most recent per class.
    Only classes that appear in *classes* and have at least one game are returned.
    Games are already sorted newest-first so slicing gives the most recent *last_n*.
    """
    groups: dict[str, list[dict]] = {tc: [] for tc in classes}
    for g in games:
        tc = (g.get("time_class") or "").lower()
        if tc in groups:
            groups[tc].append(g)
    # Slice to last_n and drop empty classes
    return {tc: gs[:last_n] for tc, gs in groups.items() if gs}


# ── Analysis ─────────────────────────────────────────────────────────────────

def analyze_games(games: list[dict]) -> dict:
    """
    Aggregate statistics across *games*.

    Returns a dict with:
      total_games, overall_win_rate, avg_accuracy,
      opening_stats, color_stats, source_stats, time_class_stats,
      problem_openings (set), strength_openings (set)
    """
    opening_stats: dict[str, dict] = {}
    color_stats = {
        "white": {"win": 0, "loss": 0, "draw": 0},
        "black": {"win": 0, "loss": 0, "draw": 0},
    }
    source_stats: dict[str, dict] = {}
    time_class_stats: dict[str, dict] = {}
    accuracy_values: list[float] = []
    result_totals = {"win": 0, "loss": 0, "draw": 0}

    for g in games:
        headers = parse_pgn_headers(g.get("pgn", ""))
        result = g.get("result", "draw")
        family = opening_family(
            headers.get("Opening") or headers.get("ECOUrl") or g.get("opening") or ""
        )

        result_totals[result] = result_totals.get(result, 0) + 1

        # Opening
        s = opening_stats.setdefault(family, {"win": 0, "loss": 0, "draw": 0})
        s[result] = s.get(result, 0) + 1

        # Colour
        color = get_my_color(g, headers)
        if color in color_stats:
            color_stats[color][result] = color_stats[color].get(result, 0) + 1

        # Source / time class
        for key, val in [("source", g.get("source", "?")), ("time_class", g.get("time_class", "?"))]:
            bucket = (source_stats if key == "source" else time_class_stats).setdefault(
                val, {"win": 0, "loss": 0, "draw": 0}
            )
            bucket[result] = bucket.get(result, 0) + 1

        # Accuracy
        acc = get_my_accuracy(g, headers)
        if acc is not None:
            accuracy_values.append(acc)

    def _wr(s: dict) -> float:
        total = s.get("win", 0) + s.get("loss", 0) + s.get("draw", 0)
        return (s.get("win", 0) / total) if total else 0.0

    opening_rates = {
        op: {**s, "total": s.get("win", 0) + s.get("loss", 0) + s.get("draw", 0), "win_rate": _wr(s)}
        for op, s in opening_stats.items()
    }

    avg_accuracy = sum(accuracy_values) / len(accuracy_values) if accuracy_values else None

    # Openings with ≥3 games that are clearly weak (<45%) or strong (>55%)
    problem_openings = {
        op for op, s in opening_rates.items() if s["total"] >= 3 and s["win_rate"] < 0.45
    }
    strength_openings = {
        op for op, s in opening_rates.items() if s["total"] >= 3 and s["win_rate"] > 0.55
    }

    return {
        "total_games": len(games),
        "overall_win_rate": _wr(result_totals),
        "avg_accuracy": avg_accuracy,
        "opening_stats": opening_rates,
        "color_stats": color_stats,
        "source_stats": source_stats,
        "time_class_stats": time_class_stats,
        "problem_openings": problem_openings,
        "strength_openings": strength_openings,
    }


# ── Scoring ──────────────────────────────────────────────────────────────────

def score_game(game: dict, analysis: dict) -> tuple[float, list[str]]:
    """
    Return (score, reasons) for a single game.
    Higher score → higher coaching value.
    """
    headers = parse_pgn_headers(game.get("pgn", ""))
    result = game.get("result", "draw")
    family = opening_family(
        headers.get("Opening") or headers.get("ECOUrl") or game.get("opening") or ""
    )
    acc = get_my_accuracy(game, headers)
    my_r = game.get("my_rating") or 0
    op_r = game.get("opponent_rating") or 0
    rating_diff = op_r - my_r if (my_r and op_r) else 0
    moves = move_count_from_pgn(game.get("pgn", ""))

    score = 0.0
    reasons: list[str] = []

    # Opening weakness signal
    if family in analysis["problem_openings"]:
        op_wr = analysis["opening_stats"][family]["win_rate"]
        if result == "loss":
            score += 3.0
            reasons.append(
                f"Loss in problematic opening — {family} ({op_wr:.0%} win rate over last {analysis['opening_stats'][family]['total']} games)"
            )
        elif result == "draw":
            score += 1.5
            reasons.append(f"Draw in problematic opening — {family} ({op_wr:.0%} win rate)")

    # Opening strength signal
    if family in analysis["strength_openings"]:
        op_wr = analysis["opening_stats"][family]["win_rate"]
        if result == "win":
            score += 2.0
            reasons.append(
                f"Win in strongest opening — {family} ({op_wr:.0%} win rate) — reinforces what's working"
            )

    # Accuracy outliers (Chess.com only)
    avg = analysis.get("avg_accuracy")
    if acc is not None and avg is not None:
        if acc < avg - 15:
            score += 2.5
            reasons.append(
                f"Accuracy crash ({acc:.0f}% vs your avg {avg:.0f}%) — worth diagnosing"
            )
        elif acc > avg + 10:
            score += 1.5
            reasons.append(
                f"High-accuracy game ({acc:.0f}%) — shows what clean play looks like"
            )

    # Rating upset: losing to weaker opponent
    if result == "loss" and rating_diff < -100:
        score += 2.0
        reasons.append(f"Loss to weaker opponent (you were {-rating_diff} points higher)")

    # Upset win: beating stronger opponent
    if result == "win" and rating_diff > 150:
        score += 1.5
        reasons.append(f"Win against stronger opponent ({rating_diff:+d} rating diff)")

    # Game length filter
    if 15 <= moves <= 65:
        score += 0.5
    elif moves < 10:
        score -= 1.5  # too short to teach anything

    # Recency bonus (games from the last 2 weeks score slightly higher)
    played_at = game.get("played_at", "")
    if played_at:
        try:
            dt = datetime.fromisoformat(played_at).replace(tzinfo=None)
            days_ago = (datetime.utcnow() - dt).days
            score += max(0.0, (14 - days_ago) / 14 * 0.5)
        except (ValueError, TypeError):
            pass

    # Games with no PGN are useless for a coach
    if not game.get("pgn"):
        score -= 3.0

    if not reasons:
        reasons.append("Representative game from the review period")

    return score, reasons


# ── Selection ─────────────────────────────────────────────────────────────────

def select_games(games: list[dict], analysis: dict, n: int = 12) -> list[dict]:
    """
    Return up to *n* games maximising coaching value with diversity constraints:
      - ≤ 2 games per opening family
      - Losses capped at ceil(n/2) so the set isn't all defeats
      - Wins capped at ceil(n/2) so the set isn't all victories
    """
    import math

    scored = sorted(
        [(score_game(g, analysis), g) for g in games],
        key=lambda x: x[0][0],
        reverse=True,
    )

    cap = math.ceil(n / 2)
    seen_openings: dict[str, int] = {}
    seen_results: dict[str, int] = {"win": 0, "loss": 0, "draw": 0}
    selected: list[dict] = []
    selected_ids: set[str] = set()

    # First pass — enforce diversity strictly
    for (sc, reasons), game in scored:
        if len(selected) >= n:
            break
        gid = game.get("game_id", "")
        if gid in selected_ids:
            continue
        result = game.get("result", "draw")
        headers = parse_pgn_headers(game.get("pgn", ""))
        family = opening_family(
            headers.get("Opening") or headers.get("ECOUrl") or game.get("opening") or ""
        )

        if seen_openings.get(family, 0) >= 2:
            continue
        if result in ("win", "loss") and seen_results.get(result, 0) >= cap:
            continue

        seen_openings[family] = seen_openings.get(family, 0) + 1
        seen_results[result] = seen_results.get(result, 0) + 1
        selected_ids.add(gid)
        selected.append({"game": game, "score": sc, "reasons": reasons})

    # Second pass — fill remaining slots (relax opening constraint)
    for (sc, reasons), game in scored:
        if len(selected) >= n:
            break
        gid = game.get("game_id", "")
        if gid not in selected_ids:
            selected_ids.add(gid)
            selected.append({"game": game, "score": sc, "reasons": reasons})

    return selected
