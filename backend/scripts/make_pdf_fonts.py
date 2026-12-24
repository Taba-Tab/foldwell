"""Makes the four fixed fonts for the PDFs from the variable web fonts. Only needed after an update of the fonts.

    .venv\\Scripts\\python -m scripts.make_pdf_fonts

PDFs cannot use variable fonts or font features. So every style becomes a file of its own, and the figures of equal width
become the normal ones, because almost every number in a document stands in a column.
"""

import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path

from fontTools.merge import Merger
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "frontend" / "node_modules" / "@fontsource-variable"
GOAL = ROOT / "backend" / "app" / "documents" / "fonts"
FONTS = {
    "head": ("bricolage-grotesque", "standard", {"wdth": 75, "wght": 800, "opsz": 40}),
    "text": ("hanken-grotesk", "wght", {"wght": 400}),
    "bold": ("hanken-grotesk", "wght", {"wght": 680}),
}


def equal_figures(font: TTFont) -> None:
    """Replaces the figures by the ones from the feature "tnum"."""
    features = font["GSUB"].table.FeatureList.FeatureRecord if "GSUB" in font else []
    lookups = {index for feature in features if feature.FeatureTag == "tnum" for index in feature.Feature.LookupListIndex}
    swaps: dict[str, str] = {}
    for index in lookups:
        for table in font["GSUB"].table.LookupList.Lookup[index].SubTable:
            swaps |= getattr(getattr(table, "ExtSubTable", table), "mapping", {})
    for table in font["cmap"].tables:
        table.cmap = {code: swaps.get(glyph, glyph) for code, glyph in table.cmap.items()}


def make(name: str, family: str, axes: str, place: Mapping[str, float], folder: Path) -> None:
    parts = []
    for letters in ("latin", "latin-ext", "vietnamese"):
        font = TTFont(SOURCE / family / "files" / f"{family}-{letters}-{axes}-normal.woff2")
        font.flavor = None
        instantiateVariableFont(font, place, inplace=True)
        equal_figures(font)
        # Features and hints are not used in a PDF, and without them the parts fit together.
        for table in ("GSUB", "GPOS", "GDEF", "STAT", "HVAR", "MVAR", "avar", "gasp", "prep", "fpgm", "cvt ", "DSIG"):
            if table in font:
                del font[table]
        parts.append(folder / f"{name}-{letters}.ttf")
        font.save(parts[-1])
    merged = Merger().merge([str(part) for part in parts])
    for entry in merged["name"].names:
        if entry.nameID in (1, 3, 4, 6, 16):
            entry.string = f"Foldwell-{name}"
    merged.save(GOAL / f"{name}.ttf")


def main() -> None:
    GOAL.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        for name, (family, axes, place) in FONTS.items():
            make(name, family, axes, place, Path(folder))
    for family in ("bricolage-grotesque", "hanken-grotesk"):
        shutil.copy(SOURCE / family / "LICENSE", GOAL / f"LICENSE-{family}.txt")
    print("\n".join(f"{file.name}  {file.stat().st_size // 1024} KB" for file in sorted(GOAL.iterdir())))


if __name__ == "__main__":
    main()
