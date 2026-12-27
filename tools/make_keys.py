#!/usr/bin/env python3
"""Draws the keys of the remote control for the bottom line of the screens as SVG. Needs fontTools.

DP_KeyStrip.py of the plugin puts the ones side by side that do something on a
screen. All are 40 high. Run it after a change here.
"""
from os.path import join

from make_badges import SKINS, Letters
from make_shapes import write

FOLDER = join(SKINS, "default_FHD", "icons")
HEIGHT, SIZE = 40, 23
WORDS = {"ok": "OK", "menu": "MENU", "info": "INFO", "video": "VIDEO", "audio": "AUDIO", "text": "TEXT", "exit": "EXIT", "channel": "CH+/-", "digits": "0-9", "groups": "</>"}
SIGNS = {"play": '<path d="M22 11L38 20L22 29Z" fill="#ffffff"/>', "scroll": '<path d="M26 12V28L16 20ZM16 12V28L6 20ZM32 12V28L42 20ZM42 12V28L52 20Z" fill="#ffffff"/>'}


def drawKey(name, width, inside):
	plate = f'<rect x="1.5" y="1.5" width="{width - 3}" height="{HEIGHT - 3}" rx="8" fill="#3a414b" stroke="#c4cad3" stroke-width="2.5"/>'
	write(join(FOLDER, f"key-{name}.svg"), (width, HEIGHT), plate + inside)


if __name__ == "__main__":
	letters = Letters("Roboto-Bold.ttf")
	for name, word in WORDS.items():
		width = round(letters.getWidth(word, SIZE)) + 24
		drawKey(name, width, letters.center(word, (12, 0, width - 24, HEIGHT), SIZE, "#ffffff"))
	for name, sign in SIGNS.items():
		drawKey(name, 58, sign)
