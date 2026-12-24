"""Saves pictures in small modern formats: python scripts/save_pictures.py <folder with PNG files> <goal>"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

QUALITY = {"avif": 62, "webp": 80}


def save(file: Path, goal: Path) -> str:
    goal.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(file) as picture:
        plain = picture.convert("RGB")
        if file.stem == "share":
            # Other pages expect this size, and not all of them know the modern formats.
            plain.resize((1200, 630), Image.Resampling.LANCZOS).save(goal.with_suffix(".jpg"), quality=86, optimize=True)
            return f"share: 1200 x 630, jpg {goal.with_suffix('.jpg').stat().st_size / 1024:.0f} KB"
        plain.save(goal.with_suffix(".avif"), quality=QUALITY["avif"], speed=4)
        plain.save(goal.with_suffix(".webp"), quality=QUALITY["webp"], method=6)
        sizes = ", ".join(f"{ending} {goal.with_suffix(f'.{ending}').stat().st_size / 1024:.0f} KB" for ending in QUALITY)
        return f"{goal.stem}: {picture.width} x {picture.height}, {sizes}"


def main() -> None:
    source, goal = Path(sys.argv[1]), Path(sys.argv[2])
    with ThreadPoolExecutor(6) as pool:
        for line in pool.map(lambda file: save(file, goal / file.relative_to(source)), sorted(source.rglob("*.png"))):
            print(line)


if __name__ == "__main__":
    main()
