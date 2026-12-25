"""Makes the small headline font of the website. Only needed after an update of the font.

    .venv\\Scripts\\python -m scripts.make_web_font

The website uses one weight and one width of Bricolage Grotesque. The file with all of them is 131 KB, this one about a quarter.
The third axis stays, because the letters of a small headline are drawn wider than those of a large one.
"""

import shutil
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "frontend" / "node_modules" / "@fontsource-variable" / "bricolage-grotesque"
GOAL = ROOT / "frontend" / "src" / "styles" / "fonts"


def main() -> None:
    GOAL.mkdir(parents=True, exist_ok=True)
    for letters in ("latin", "latin-ext", "vietnamese"):
        font = TTFont(SOURCE / "files" / f"bricolage-grotesque-{letters}-standard-normal.woff2")
        instantiateVariableFont(font, {"wdth": 75, "wght": 800}, inplace=True)
        font.flavor = "woff2"
        goal = GOAL / f"headline-{letters}.woff2"
        font.save(goal)
        print(f"{goal.name}  {goal.stat().st_size / 1024:.0f} KB")
    shutil.copy(SOURCE / "LICENSE", GOAL / "LICENSE.txt")


if __name__ == "__main__":
    main()
