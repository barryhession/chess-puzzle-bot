"""
post_game_of_week.py
--------------------
Render and post the Game of the Week.

Usage:
    python post_game_of_week.py --preview     # render reel to output/game_of_week.mp4
    python post_game_of_week.py --publish     # upload + post to Instagram
    python post_game_of_week.py --preview --theme blue  # override theme
"""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from src.reel_renderer import render_game_reel
from src.themes import THEME_NAMES
from src.image_host import upload_video
from src import instagram

OUTPUT_DIR = Path(__file__).parent / "output"
GOTW_JSON = OUTPUT_DIR / "gotw.json"
GOTW_VIDEO = OUTPUT_DIR / "game_of_week.mp4"


def load_gotw() -> dict:
    """Load the selected Game of the Week from gotw.json."""
    if not GOTW_JSON.exists():
        raise FileNotFoundError(
            f"{GOTW_JSON} not found. Run game_of_week.py first to select a game."
        )
    return json.loads(GOTW_JSON.read_text(encoding="utf-8"))


def parse_pgn_moves(pgn_text: str) -> list[str]:
    """Parse PGN and return SAN moves using python-chess."""
    import chess
    import chess.pgn
    import io

    pgn_io = io.StringIO(pgn_text)
    game = chess.pgn.read_game(pgn_io)

    moves_san = []
    board = game.board()
    for move in game.mainline_moves():
        san = board.san(move)
        moves_san.append(san)
        board.push(move)

    return moves_san


def build_caption(gotw: dict) -> str:
    """Build the Instagram caption for Game of the Week."""
    opening = gotw.get("opening_name", "Unknown Opening")
    color = gotw.get("color", "White")
    moves = gotw.get("move_count", 0)
    my_r = gotw.get("my_rating", "?")
    op_r = gotw.get("opponent_rating", "?")
    result = "Won by resignation"

    opening_tag = opening.replace(" ", "").replace("'", "")[:20]

    # Chess pawn emoji for Instagram (console can't display it)
    pawn = chr(9823)

    caption = f"Game of the Week {pawn}\n\n"
    caption += f"{opening} · {result} · {moves} moves\n"
    caption += f"Played {color} against a {op_r}-rated opponent ({my_r} vs {op_r})\n\n"
    caption += f"Studying the {opening} is starting to pay off. This game felt\n"
    caption += f"competitive from the opening through the endgame.\n\n"
    caption += f"#TheChessSignal #GameOfTheWeek #{opening_tag} #ChessImprovement #RapidChess #AdultChessImprover"

    return caption


def main():
    parser = argparse.ArgumentParser(description="Post Game of the Week.")
    parser.add_argument("--preview", action="store_true",
                        help="Render reel to output/game_of_week.mp4")
    parser.add_argument("--publish", action="store_true",
                        help="Upload and post to Instagram")
    parser.add_argument("--theme", default="blue", choices=THEME_NAMES,
                        help="Board colour theme (default: blue)")
    args = parser.parse_args()

    if not args.preview and not args.publish:
        parser.error("Specify --preview or --publish")

    # Load the selected game
    gotw = load_gotw()

    opening = gotw.get("opening_name", "Unknown")
    color = gotw.get("color", "White")
    moves = gotw.get("move_count", 0)
    my_r = gotw.get("my_rating", "?")
    op_r = gotw.get("opponent_rating", "?")

    print(f"Game of the Week: {opening}")
    print(f"  {color} ({my_r} vs {op_r}) · {moves} moves")
    print(f"  Theme: {args.theme}")

    # Parse PGN to SAN moves
    pgn = gotw.get("pgn", "")
    if not pgn:
        print("Error: No PGN data for this game.")
        return

    moves_san = parse_pgn_moves(pgn)
    print(f"  Parsed {len(moves_san)} SAN moves")

    # Build caption
    caption = build_caption(gotw)

    if args.preview:
        # Render reel
        print("\nRendering reel...")
        render_game_reel(
            moves_san=moves_san,
            result="1-0",
            time_control="10 min rapid",
            header_title="Game of the Week",
            header_subtitle=f"Playing {color}",
            output_path=GOTW_VIDEO,
            theme_name=args.theme,
        )
        size_mb = GOTW_VIDEO.stat().st_size / 1024 / 1024
        print(f"\nReel saved: {GOTW_VIDEO} ({size_mb:.1f} MB)")
        print(f"\nCaption (for Instagram):")
        # Print caption without emoji to avoid console encoding errors
        safe_caption = caption.encode("ascii", "replace").decode("ascii")
        print(safe_caption)
        print(f"\nNext: watch the video, then run:")
        print(f"  python post_game_of_week.py --publish")

    elif args.publish:
        # Upload video
        print("\nUploading video...")
        video_url = upload_video(GOTW_VIDEO)
        print(f"Uploaded: {video_url}")

        # Publish as Reel
        print("\nPublishing Reel...")
        media_id = instagram.publish_reel(video_url, caption)
        print(f"Reel published! Media ID: {media_id}")

        # Post to Stories
        print("\nPosting to Stories...")
        try:
            instagram.post_stories(video_url)
            print("Stories posted!")
        except Exception as e:
            print(f"Stories failed: {e}")

        print(f"\nDone! Game of the Week is live.")


if __name__ == "__main__":
    main()
