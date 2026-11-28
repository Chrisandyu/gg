"""Detect "big emoji" images: the iPhone emoji stickers that arrive as image0.png.

They are square PNGs with transparent corners. Screenshots and photos are not.
Each candidate is downloaded once; results go in bigemoji_cache.json, and each
distinct emoji image is saved to assets/emoji/<hash>.png for the page.
"""
import hashlib
import io
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent
CACHE = ROOT / "bigemoji_cache.json"
ASSETS = ROOT / "assets" / "emoji"
CANDIDATE_NAME = re.compile(r"image\d*\.png", re.IGNORECASE)
MAX_BYTES = 80_000  # emoji stickers are 4-30 KB; screenshots are far bigger


def is_candidate(attachment):
    return CANDIDATE_NAME.fullmatch(attachment["fileName"]) and attachment["fileSizeBytes"] < MAX_BYTES


def classify(attachment):
    """Return the image hash if it is a big emoji, else None."""
    request = urllib.request.Request(attachment["url"], headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(request, timeout=30).read()
    image = Image.open(io.BytesIO(raw)).convert("RGBA")
    w, h = image.size
    corners = [image.getpixel(p)[3] for p in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]]
    if w != h or any(corners):
        return None
    digest = hashlib.md5(raw).hexdigest()[:16]
    thumb = ASSETS / f"{digest}.png"
    if not thumb.exists():
        image.resize((128, 128), Image.LANCZOS).save(thumb, optimize=True)
    return digest


def detect(messages):
    """Map attachment id -> emoji hash (or None) for every candidate, using the cache."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    todo = [a for m in messages if not m["author"]["isBot"]
            for a in m["attachments"] if is_candidate(a) and a["id"] not in cache]
    if todo:
        ASSETS.mkdir(parents=True, exist_ok=True)
        print(f"Checking {len(todo)} images for big emojis...")
        with ThreadPoolExecutor(16) as pool:
            for a, digest in zip(todo, pool.map(classify, todo)):
                cache[a["id"]] = digest
        CACHE.write_text(json.dumps(cache))
    return cache
