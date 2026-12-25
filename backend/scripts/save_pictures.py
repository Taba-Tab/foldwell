"""Saves pictures in small modern formats: python scripts/save_pictures.py <folder with PNG files> <goal>"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

QUALITY = {"avif": 58, "webp": 76}
# Folder: width, end of the name and format. AVIF for almost everybody, WebP for older browsers.
SIZES = {
    "items": [(1200, "", "avif"), (480, "-small", "avif"), (720, "", "webp")],
    "ideas": [(1920, "", "avif"), (960, "-small", "avif"), (1280, "", "webp")],
    "areas": [(1920, "", "avif"), (960, "-small", "avif"), (1280, "", "webp")],
    "wide": [(1920, "", "avif"), (960, "-small", "avif"), (1280, "", "webp")],
    "life": [(1920, "", "avif"), (1280, "", "webp")],
    "phone": [(960, "", "avif"), (960, "", "webp")],
}


def save(file: Path, goal: Path) -> str:
    goal.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(file) as picture:
        plain = picture.convert("RGB")
        if "share" in (file.stem, file.parent.parent.name):
            # Other pages expect this size, and not all of them know the modern formats.
            plain.resize((1200, 630), Image.Resampling.LANCZOS).save(goal.with_suffix(".jpg"), quality=86 if file.stem == "share" else 74, optimize=True)
            return f"share {goal.stem}: 1200 x 630, jpg {goal.with_suffix('.jpg').stat().st_size / 1024:.0f} KB"
        said = []
        for width, end, ending in SIZES.get(file.parent.name, [(picture.width, "", "avif"), (picture.width, "", "webp")]):
            image = plain if width == picture.width else plain.resize((width, round(width * picture.height / picture.width)), Image.Resampling.LANCZOS)
            name = goal.with_name(f"{goal.name}{end}.{ending}")
            # Each format takes only the one of the two that it knows: how long it may think about a smaller file.
            image.save(name, quality=QUALITY[ending], speed=6, method=6)
            said.append(f"{ending} {width} px {name.stat().st_size / 1024:.0f} KB")
        return f"{goal.name}: {', '.join(said)}"


def main() -> None:
    source, goal = Path(sys.argv[1]), Path(sys.argv[2])
    with ThreadPoolExecutor(8) as pool:
        for line in pool.map(lambda file: save(file, goal / file.relative_to(source).with_suffix("")), sorted(source.rglob("*.png"))):
            print(line)


if __name__ == "__main__":
    main()
