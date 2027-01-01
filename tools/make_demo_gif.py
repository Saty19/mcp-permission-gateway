#!/usr/bin/env python3
"""Render a terminal-style demo GIF from real captured CLI output.

Usage: python tools/make_demo_gif.py <captured-output.txt> <out.gif> "<window title>" "<command shown>"
Each frame reveals more lines of the captured output, like a terminal replay.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SANS = "/usr/share/fonts/truetype/sand-box/google/Noto Sans/NotoSans-VariableFont_wdth,wght.ttf"

BG = (13, 17, 23)
PANEL = (22, 27, 34)
BAR = (33, 38, 45)
FG = (201, 209, 217)
DIM = (139, 148, 158)
GREEN = (63, 185, 80)
RED = (248, 81, 73)
AMBER = (210, 153, 34)
CYAN = (88, 166, 255)

FS = 17
LH = 25
PAD_X = 28
TOP = 52


def colour(line: str) -> tuple[int, int, int]:
    s = line.strip()
    if "[ALLOW" in line or " ALLOW " in line or s.startswith("ALLOW") or "audit verify: OK" in line or "passed" in s:
        return GREEN
    if "[BLOCKED" in line or " DENY " in line or "DENIED" in line or "401" in line or "FAIL" in line:
        return RED
    if "[APPROVAL" in line or " HOLD " in line or "CHANGED" in line or "WARNING" in line:
        return AMBER
    if s.startswith("$"):
        return CYAN
    if set(s) <= set("-= ") and s:
        return DIM
    return FG


def main() -> int:
    src, out, title, command = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    lines = ["$ " + command] + Path(src).read_text(encoding="utf-8").rstrip("\n").split("\n")
    font = ImageFont.truetype(MONO, FS)
    title_font = ImageFont.truetype(SANS, 15)
    char_w = font.getlength("M")
    width = int(max(char_w * max(len(l) for l in lines), 600) + PAD_X * 2)
    height = TOP + LH * len(lines) + 24

    def frame(n: int) -> Image.Image:
        img = Image.new("RGB", (width, height), BG)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, width - 1, height - 1], radius=14, fill=PANEL, outline=BAR, width=2)
        d.rounded_rectangle([0, 0, width - 1, TOP - 8], radius=14, fill=BAR)
        d.rectangle([0, TOP - 22, width - 1, TOP - 8], fill=BAR)
        for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([20 + i * 22, 15, 33 + i * 22, 28], fill=c)
        tw = title_font.getlength(title)
        d.text(((width - tw) / 2, 12), title, font=title_font, fill=DIM)
        for i, line in enumerate(lines[:n]):
            d.text((PAD_X, TOP + i * LH), line, font=font, fill=colour(line))
        return img

    frames, durations = [], []
    step = 1 if len(lines) < 30 else 2
    # Poster frame first, so link previews and paused views show the full result.
    frames.append(frame(len(lines))); durations.append(2500)
    frames.append(frame(1)); durations.append(900)
    for n in range(2, len(lines) + 1, step):
        frames.append(frame(n)); durations.append(420)
    frames.append(frame(len(lines))); durations.append(4500)
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=64) for f in frames]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True, disposal=1)
    print(f"wrote {out} ({width}x{height}, {len(frames)} frames)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
