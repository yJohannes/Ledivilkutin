"""Render docs/simulation.gif from the simulation code that runs on the device.

Needs gcc or clang on PATH, and Pillow (pip install pillow).

    python docs/simulation_gif/make_gif.py
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1] / "c" / "sim"
OUTPUT = HERE.parent / "simulation.gif"

LEDS = 16
CELL = 24       # Pixels per LED
MARGIN = 8
FRAME_MS = 50   # 20 FPS, same as the device

BACKGROUND = (12, 12, 14)
# Amber LED at brightness levels 0-3
COLORS = [(34, 25, 14), (112, 62, 8), (186, 106, 10), (255, 160, 20)]

# Same features as in atmega8515/build.bat
DEFINES = [
    "SIM_INTEGRATION_ENABLED",
    "SIM_COLLISIONS_ENABLED",
    "SIM_COM_ENABLED",
    "SIM_FRICTION_ENABLED",
    "SIM_USE_POINTER_ITERATION",
]


def capture_frames() -> bytes:
    """Compile capture.c with the real simulation, run it and return its output."""
    compiler = shutil.which("gcc") or shutil.which("clang")
    if compiler is None:
        sys.exit("gcc or clang is needed to compile the simulation.")

    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "capture.exe"
        raw = Path(tmp) / "frames.bin"

        subprocess.run(
            [
                compiler, "-O2",
                *(f"-D{name}" for name in DEFINES),
                f"-I{SIM / 'include' / 'sim'}",
                f"-I{SIM / 'src'}",
                str(HERE / "capture.c"),
                str(SIM / "src" / "sim.c"),
                str(SIM / "src" / "int_arithmetic.c"),
                "-o", str(exe),
                "-lm",
            ],
            check=True,
        )
        subprocess.run([str(exe), str(raw)], check=True)
        return raw.read_bytes()


def led_tile(color: tuple[int, int, int]) -> Image.Image:
    """One LED as a smooth-edged dot."""
    scale = 4
    size = CELL * scale
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([12, 12, size - 13, size - 13], fill=255)
    mask = mask.resize((CELL, CELL), Image.LANCZOS)

    tile = Image.new("RGB", (CELL, CELL), BACKGROUND)
    tile.paste(color, (0, 0, CELL, CELL), mask)
    return tile


def main() -> None:
    data = capture_frames()
    tiles = [led_tile(color) for color in COLORS]
    size = LEDS * CELL + 2 * MARGIN

    # One palette shared by all frames keeps the file small.
    sample = Image.new("RGB", (CELL * len(tiles), CELL))
    for level, tile in enumerate(tiles):
        sample.paste(tile, (level * CELL, 0))
    palette = sample.quantize(32)

    frames = []
    for start in range(0, len(data), LEDS * LEDS):
        frame = Image.new("RGB", (size, size), BACKGROUND)
        for i, level in enumerate(data[start:start + LEDS * LEDS]):
            y, x = divmod(i, LEDS)
            frame.paste(tiles[level], (MARGIN + x * CELL, MARGIN + y * CELL))
        frames.append(frame.quantize(palette=palette, dither=Image.Dither.NONE))

    frames[0].save(
        OUTPUT,
        save_all=True,
        append_images=frames[1:],
        duration=FRAME_MS,
        loop=0,
    )
    print(f"Wrote {OUTPUT} ({len(frames)} frames)")


if __name__ == "__main__":
    main()
