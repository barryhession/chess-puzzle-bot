"""
create_game_reel.py
-------------------
Render a chess game as an Instagram Reel (MP4).

Usage:
    python create_game_reel.py                          # uses inputs/game.pgn
    python create_game_reel.py --pgn game.pgn           # from PGN file
    python create_game_reel.py --moves "d4 d5 Nc3 ..." # from move string
"""

import argparse
import re
import tempfile
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from src.reel_renderer import render_game_reel
from src.themes import THEME_NAMES

OUTPUT_DIR = Path(__file__).parent / "output"
# Personal games stay local: inputs/*.pgn is git-ignored
DEFAULT_PGN = Path(__file__).parent / "inputs" / "game.pgn"



def parse_pgn_moves(pgn_text: str) -> tuple[list[str], str, str]:
    """Extract SAN moves, result, and time control from PGN text."""
    result_match = re.search(r'\[Result "([^"]+)"\]', pgn_text)
    result = result_match.group(1) if result_match else "1-0"

    tc_match = re.search(r'\[TimeControl "([^"]+)"\]', pgn_text)
    tc_raw = tc_match.group(1) if tc_match else "600"
    try:
        secs = int(tc_raw)
        if secs >= 3600:
            tc_label = f"{secs // 3600} hr rapid"
        elif secs >= 60:
            tc_label = f"{secs // 60} min rapid"
        else:
            tc_label = f"{secs}s bullet"
    except ValueError:
        tc_label = tc_raw

    # Strip headers
    moves_section = re.sub(r'\[.*?\]\s*', '', pgn_text).strip()
    # Strip result and comments
    moves_section = re.sub(r'\{[^}]*\}', '', moves_section)
    moves_section = re.sub(r'1-0|0-1|1/2-1/2|\*', '', moves_section)
    # Remove move numbers
    moves_section = re.sub(r'\d+\.\.\.', '', moves_section)
    moves_section = re.sub(r'\d+\.', '', moves_section)
    # Split into tokens
    tokens = moves_section.split()
    moves = [t for t in tokens if t and not t.startswith('[')]

    return moves, result, tc_label


def parse_san_moves_from_uci(pgn_text: str) -> tuple[list[str], str, str]:
    """Parse PGN and return SAN moves using python-chess for accuracy."""
    import chess
    import chess.pgn
    import io

    result_match = re.search(r'\[Result "([^"]+)"\]', pgn_text)
    result = result_match.group(1) if result_match else "1-0"

    tc_match = re.search(r'\[TimeControl "([^"]+)"\]', pgn_text)
    tc_raw = tc_match.group(1) if tc_match else "600"
    try:
        secs = int(tc_raw)
        if secs >= 3600:
            tc_label = f"{secs // 3600} hr rapid"
        elif secs >= 60:
            tc_label = f"{secs // 60} min rapid"
        else:
            tc_label = f"{secs}s bullet"
    except ValueError:
        tc_label = tc_raw

    pgn_io = io.StringIO(pgn_text)
    game = chess.pgn.read_game(pgn_io)

    moves_san = []
    board = game.board()
    for move in game.mainline_moves():
        san = board.san(move)
        moves_san.append(san)
        board.push(move)

    return moves_san, result, tc_label


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a chess game as a Reel.")
    parser.add_argument("--pgn", default="", help="Path to a PGN file")
    parser.add_argument("--moves", default="", help="Space-separated SAN moves")
    parser.add_argument("--result", default="1-0", help="Game result")
    parser.add_argument("--time-control", default="10 min rapid", help="Time control label")
    parser.add_argument("--header", default="Game Replay", help="Header title")
    parser.add_argument("--subtitle", default="Playing White", help="Header subtitle")
    parser.add_argument("--theme", default="classic", choices=THEME_NAMES,
                        help="Board colour theme")
    parser.add_argument("--dry-run", action="store_true", help="Render only, don't post")
    args = parser.parse_args()

    if args.pgn:
        pgn_text = Path(args.pgn).read_text(encoding="utf-8")
        moves_san, result, tc_label = parse_san_moves_from_uci(pgn_text)
    elif args.moves:
        moves_san = args.moves.split()
        result = args.result
        tc_label = args.time_control
    else:
        if not DEFAULT_PGN.exists():
            raise SystemExit(f"No game given: pass --pgn or --moves, or create {DEFAULT_PGN}")
        pgn_text = DEFAULT_PGN.read_text(encoding="utf-8")
        moves_san, result, tc_label = parse_san_moves_from_uci(pgn_text)

    print(f"Moves: {len(moves_san)}")
    print(f"Result: {result}")
    print(f"Time control: {tc_label}")
    print(f"Theme: {args.theme}")

    output_path = OUTPUT_DIR / f"game_reel_{args.theme}.mp4"
    print(f"Rendering game reel -> {output_path}")
    print("This may take 30-60 seconds...")

    render_game_reel(
        moves_san=moves_san,
        result=result,
        time_control=tc_label,
        header_title=args.header,
        header_subtitle=args.subtitle,
        output_path=output_path,
        theme_name=args.theme,
    )

    size_mb = output_path.stat().st_size / 1024 / 1024
    print(f"Done! Reel saved -> {output_path}  ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
