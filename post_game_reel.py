"""
post_game_reel.py
-----------------
Upload and publish a game reel to Instagram as a Reel + Stories.

Usage:
    python post_game_reel.py                      # posts output/game_reel_blue.mp4
    python post_game_reel.py --video path/to.mp4  # custom video
    python post_game_reel.py --dry-run            # upload only, don't publish
"""

import argparse
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from src.image_host import upload_video
from src import instagram

OUTPUT_DIR = Path(__file__).parent / "output"

DEFAULT_CAPTION = """Finding my way back with the Jobava London ♟️

Played this as White and won by resignation. Been studying GM Simon Williams' new course on the Jobava London and it's starting to click.

The early Bf4 and Nc3 setup gives White a really aggressive position without needing to memorize a ton of theory. Still plenty to learn but enjoying the attacking chances it creates.

If you haven't checked out GingerGM's course on it, well worth a look.

.
.
.
#TheChessSignal #JobavaLondon #GingerGM #ChessImprovement #RapidChess #AdultChessImprover"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Post a game reel to Instagram.")
    parser.add_argument("--video", default="", help="Path to MP4 video")
    parser.add_argument("--caption", default="", help="Custom caption (overrides default)")
    parser.add_argument("--dry-run", action="store_true", help="Upload only, don't publish")
    args = parser.parse_args()

    video_path = Path(args.video) if args.video else OUTPUT_DIR / "game_reel_blue.mp4"
    if not video_path.exists():
        print(f"Error: video not found: {video_path}")
        return

    caption = args.caption if args.caption else DEFAULT_CAPTION

    print(f"Video: {video_path}")
    print(f"Size: {video_path.stat().st_size / 1024 / 1024:.1f} MB")

    # Upload video to public host
    print("\nUploading video...")
    video_url = upload_video(video_path)
    print(f"Uploaded: {video_url}")

    if args.dry_run:
        print("\nDry run — skipping publish.")
        return

    # Publish as Reel (appears in feed + Reels tab)
    print("\nPublishing Reel...")
    media_id = instagram.publish_reel(video_url, caption)
    print(f"Reel published! Media ID: {media_id}")

    # Post to Stories
    print("\nPosting to Stories...")
    instagram.post_stories(video_url)
    print("Done!")


if __name__ == "__main__":
    main()
