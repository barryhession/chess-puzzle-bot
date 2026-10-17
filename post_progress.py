"""Post a rating progress image to Instagram."""
import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from src.image_host import upload_image
from src import instagram

image_path = Path(__file__).parent / "inputs" / "Progress1.png"

caption = """Finding my way back ♟️

724 → 901 rapid since 18 August. A gain of 177 points, and a bit of confidence returning.

For context, I'm coming back to chess rather than starting from scratch. I reached 1,259 rapid a few years ago, then spent a long stretch mostly playing bullet. Some of this progress is shaking off the rust and remembering things I used to know.

There's still plenty to work on: slowing down, checking my opponent's threats, and making better use of the clock.

Happy with the progress so far. Next stop: working my way back towards 1,000.

Anyone else returning to chess after a long break?

#TheChessSignal #AdultChessImprover #ChessJourney #ChessImprovement #RapidChess"""

print("Uploading image...")
image_url = upload_image(image_path)
print(f"Uploaded: {image_url}")

print("Publishing to Instagram...")
media_id = instagram.publish(image_url, caption)
print(f"Published! Media ID: {media_id}")

print("Posting to Stories...")
instagram.post_stories_image(image_url)
print("Done!")
