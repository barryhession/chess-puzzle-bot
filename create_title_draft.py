"""
create_title_draft.py
---------------------
Create an Instagram draft announcing a chess title, built around the
title certificate (PDF or image).

Usage:
    python create_title_draft.py certificate.pdf \
        --title "Arena Candidate Master" --abbrev ACM \
        --stat "Rapid 1000 → 1233 in one week" --stat "Best win: 1953"

Output (same layout as news drafts, so publish_news.py can post it):
    news/drafts/YYYY-MM-DD_HHMMSS_title/
        ├── graphic.png
        ├── caption.txt
        └── manifest.json

Review the draft, then run:
    python publish_news.py news/drafts/<folder>
"""

import argparse
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

from src.news_renderer import (
    ACCENT,
    BG_COLOR,
    CANVAS_H,
    CANVAS_W,
    DIVIDER,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    _load_font,
)

DRAFTS_DIR = Path(__file__).parent / "news" / "drafts"

HASHTAGS = [
    "#chess", "#fide", "#chesstitle", "#worldchess", "#chessimprovement",
    "#chessplayer", "#chesslife", "#chessclub", "#rapidchess", "#chesstraining",
    "#irishchess", "#chesslove",
]


def load_certificate(path: Path) -> Image.Image:
    """Load the certificate, rasterising the first page if it is a PDF."""
    if path.suffix.lower() != ".pdf":
        return Image.open(path).convert("RGB")
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "cert"
        subprocess.run(
            ["pdftoppm", "-png", "-r", "200", "-f", "1", "-l", "1", "-singlefile",
             str(path), str(prefix)],
            check=True,
        )
        return Image.open(f"{prefix}.png").convert("RGB")


# Fractional box (left, top, right, bottom) covering the holder's name on a
# FIDE title diploma. Pixelated so the name can't be recovered.
FIDE_NAME_BOX = (0.25, 0.515, 0.75, 0.58)


def redact(cert: Image.Image, box: tuple[float, float, float, float]) -> Image.Image:
    """Pixelate a fractional region of the certificate."""
    l, t, r, b = (int(v * d) for v, d in zip(box, (cert.width, cert.height) * 2))
    region = cert.crop((l, t, r, b))
    small = region.resize((max(1, region.width // 110), max(1, region.height // 110)), Image.BILINEAR)
    cert = cert.copy()
    cert.paste(small.resize(region.size, Image.NEAREST), (l, t))
    return cert


def render_title_graphic(cert: Image.Image, title: str, abbrev: str,
                         stats: list[str], output_path: Path) -> Path:
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_COLOR)
    draw = ImageDraw.Draw(canvas)
    cx = CANVAS_W // 2

    draw.text((cx, 60), "@thechesssignal", fill=ACCENT, font=_load_font(30), anchor="mt")
    draw.text((cx, 110), "FIRST FIDE TITLE", fill=TEXT_PRIMARY, font=_load_font(64), anchor="mt")
    draw.text((cx, 192), f"{title} ({abbrev})", fill=ACCENT, font=_load_font(36), anchor="mt")

    # Certificate, scaled to fit the middle band, with a thin gold frame.
    top, bottom = 260, CANVAS_H - (90 + 50 * len(stats))
    max_w, max_h = CANVAS_W - 200, bottom - top
    scale = min(max_w / cert.width, max_h / cert.height)
    cert = cert.resize((int(cert.width * scale), int(cert.height * scale)), Image.LANCZOS)
    x = (CANVAS_W - cert.width) // 2
    canvas.paste(cert, (x, top))
    draw.rectangle([x - 4, top - 4, x + cert.width + 3, top + cert.height + 3],
                   outline=ACCENT, width=3)

    y = top + cert.height + 30
    draw.line([(80, y), (CANVAS_W - 80, y)], fill=DIVIDER, width=2)
    y += 25
    for stat in stats:
        draw.text((cx, y), stat, fill=TEXT_SECONDARY, font=_load_font(30), anchor="mt")
        y += 50

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(output_path), "PNG")
    return output_path


def build_caption(title: str, abbrev: str) -> str:
    lines = [
        f"First FIDE title: {title} ({abbrev}) ♟️",
        "",
        "Thousands of bullet games over the years, then one focused week of "
        "rapid tournaments on World Chess, FIDE's official online platform. "
        f"{abbrev} means holding the rating across 50 rated tournament games, "
        "so it rewards consistency, not one lucky streak.",
        "",
        "It's an online title, not an over-the-board one, but it's official, "
        "it sits on my FIDE profile, and it's proof that adult improvement is real.",
        "",
        "Next target: AFM (1400). Then over-the-board.",
        "",
        "Chasing a title of your own? Tell me in the comments 👇",
        "",
        " ".join(HASHTAGS),
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Create a title announcement draft")
    parser.add_argument("certificate", type=Path, help="Certificate PDF or image")
    parser.add_argument("--title", default="Arena Candidate Master")
    parser.add_argument("--abbrev", default="ACM")
    parser.add_argument("--stat", action="append", default=[], help="Footer line (repeatable)")
    parser.add_argument("--show-name", action="store_true",
                        help="Don't pixelate the holder's name on the certificate")
    parser.add_argument("--out", type=Path, help="Draft folder (default: news/drafts/<timestamp>_title)")
    args = parser.parse_args()

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
    draft_dir = args.out or DRAFTS_DIR / f"{timestamp}_title"
    draft_dir.mkdir(parents=True, exist_ok=True)

    cert = load_certificate(args.certificate)
    if not args.show_name:
        cert = redact(cert, FIDE_NAME_BOX)
    render_title_graphic(cert, args.title, args.abbrev, args.stat, draft_dir / "graphic.png")

    caption = build_caption(args.title, args.abbrev)
    (draft_dir / "caption.txt").write_text(caption, encoding="utf-8")
    (draft_dir / "manifest.json").write_text(json.dumps({
        "created_at": datetime.now(timezone.utc).isoformat(),
        "type": "title_announcement",
        "title": args.title,
        "abbrev": args.abbrev,
        "stories": [],
        "skipped": [],
        "status": "draft",
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[title] Draft saved: {draft_dir}")
    print(caption)
    print(f"\nReview, then run:\n  python publish_news.py {draft_dir}")


if __name__ == "__main__":
    main()
