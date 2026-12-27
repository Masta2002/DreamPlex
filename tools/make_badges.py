#!/usr/bin/env python3
"""Draws the signs for resolution, HDR, sound, codec, aspect ratio and rating as SVG. Needs fontTools.

One look for all of them, only words and numbers, no logos of a company. The
letters come from the fonts of the plugin as outlines: enigma2 reads the files
with nanosvg, and that knows no text.

SIGNS is also the order of the pictures in "pixmaps" of a skin, DP_MediaFacts.py
of the plugin has the numbers for it: add new ones at the end only. Run this
after a change here, then make_skins.py.
"""
from glob import glob
from os import makedirs
from os.path import dirname, join
from re import compile as reCompile

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

from make_shapes import write

PLUGIN = join(dirname(dirname(__file__)), "src", "DreamPlex")
SKINS = join(PLUGIN, "skins")
BOX = "/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/skins"
GOLD, WHITE, DARK = "#ffc21a", "#ffffff", "#14181d"

# name of the file: what stands in it. Two words: side by side, "/" between them: one below the other
SIGNS = {
	"resolution": (
		("1080", "1080"), ("720", "720"), ("sd", "SD"), ("4k", "4K"), ("480", "480"), ("576", "576"), ("1440", "1440"), ("8k", "8K"),
		("4k-hdr", "4K|HDR"), ("4k-hdr10plus", "4K|HDR10+"), ("4k-dv", "4K|DV"), ("4k-hlg", "4K|HLG"),
		("1080-hdr", "1080|HDR"), ("1080-hdr10plus", "1080|HDR10+"), ("1080-dv", "1080|DV"), ("1080-hlg", "1080|HLG")),
	"audio": (
		("dts", "DTS"), ("ac3", "DD"), ("mp2", "MP2"), ("mp3", "MP3"), ("eac3", "DD+"), ("aac", "AAC"), ("opus", "OPUS"), ("truehd", "TrueHD"),
		("dtshd", "DTS-HD"), ("flac", "FLAC"), ("pcm", "PCM"), ("eac3-atmos", "DD+/ATMOS"), ("truehd-atmos", "TrueHD/ATMOS"), ("dtsx", "DTS:X"),
		("vorbis", "VORBIS"), ("wma", "WMA"), ("alac", "ALAC"), ("dtshd-ma", "DTS-HD/MASTER")),
	"codec": (
		("vc1", "VC-1"), ("h264", "H.264"), ("mpeg4", "MPEG-4"), ("mpeg2", "MPEG-2"), ("hevc", "HEVC"), ("av1", "AV1"), ("vp9", "VP9"),
		("mpeg1", "MPEG-1"), ("vp8", "VP8"), ("vvc", "VVC"), ("wmv", "WMV"), ("divx", "DivX")),
	"aspect": (("4_3", "4:3"), ("16_9", "16:9"), ("2.35", "21:9"), ("2.20", "2.20"), ("1.66", "1.66"), ("1.85", "1.85")),
	"rated": (
		("pg13", "PG-13"), ("pg", "PG"), ("r", "R"), ("nc17", "NC-17"), ("fsk0", "0"), ("not", "NR"), ("fsk6", "6"), ("fsk12", "12"), ("fsk16", "16"), ("fsk18", "18"),
		("g", "G"), ("tv-y", "TV-Y"), ("tv-y7", "TV-Y7"), ("tv-g", "TV-G"), ("tv-pg", "TV-PG"), ("tv-14", "TV-14"), ("tv-ma", "TV-MA"),
		("u", "U"), ("12a", "12A"), ("7", "7"), ("9", "9"), ("10", "10"), ("11", "11"), ("13", "13"), ("14", "14"), ("15", "15"), ("17", "17")),
}
FSK = {"fsk0": ("#f4f4f4", DARK), "fsk6": ("#ffd500", DARK), "fsk12": ("#1f9c3a", WHITE), "fsk16": ("#0a7fc9", WHITE), "fsk18": ("#d8121f", WHITE)}
WIDGETS = {"resolution": "resolution", "sound": "audio", "codec": "codec", "aspect": "aspect", "rated": "rated"}
# folder of the skin: size of the picture and height of the sign in it
SIZES = {
	"default_FHD": {"resolution": (102, 38, 34), "audio": (80, 38, 34), "codec": (100, 48, 34), "aspect": (64, 48, 34), "rated": (64, 64, 56)},
	"YouPlex-Blue_FHD": {"resolution": (161, 109, 56), "audio": (161, 109, 56), "codec": (161, 109, 56), "aspect": (120, 109, 56), "rated": (249, 57, 56)},
	"Plex_Experience_FHD": {"resolution": (190, 60, 48), "audio": (97, 56, 44), "codec": (121, 56, 44)},
}
# whose pictures a skin takes
SOURCES = {"YouPlex-Green_FHD": "YouPlex-Blue_FHD", "YouPlex-Purple_FHD": "YouPlex-Blue_FHD", "YouPlex-Red_FHD": "YouPlex-Blue_FHD"}


class Letters:
	def __init__(self, name):
		self.font = TTFont(join(PLUGIN, "fonts", name))
		self.glyphs, self.names, self.widths = self.font.getGlyphSet(), self.font.getBestCmap(), self.font["hmtx"]
		self.unit = self.font["head"].unitsPerEm
		self.capital = self.font["OS/2"].sCapHeight / self.unit

	def getWidth(self, text, size):
		return sum(self.widths[self.names[ord(x)]][0] for x in text) * size / self.unit

	def draw(self, text, left, base, size, color):
		"""@param base: the line the letters stand on"""
		pen, factor = SVGPathPen(self.glyphs, lambda x: f"{x:.1f}".rstrip("0").rstrip(".")), size / self.unit
		for letter in text:
			name = self.names[ord(letter)]
			self.glyphs[name].draw(TransformPen(pen, (factor, 0, 0, -factor, left, base)))
			left += self.widths[name][0] * factor
		return f'<path d="{pen.getCommands()}" fill="{color}"/>'

	def center(self, text, box, size, color):
		"""@return: the text in the middle of the box, smaller if it is too wide"""
		left, top, width, height = box
		wide = self.getWidth(text, size)
		if wide > width:
			size, wide = size * width / wide, width
		return self.draw(text, left + (width - wide) / 2, top + height / 2 + self.capital * size / 2, size, color)


class BadgeMaker:
	def __init__(self):
		self.letters = Letters("Roboto-Bold.ttf")

	def drawPlate(self, left, top, width, height, corner):
		"""Half clear inside, so that it can be read on every picture."""
		line = max(1.5, height / 20)
		return f'<rect x="{left + line / 2:g}" y="{top + line / 2:g}" width="{width - line:g}" height="{height - line:g}" rx="{corner:g}" fill="#000000" fill-opacity="0.45" stroke="{WHITE}" stroke-width="{line:g}"/>'

	def drawOne(self, text, box, size, corner):
		left, top, width, height = box
		wide = min(width, max(height * 1.35, self.letters.getWidth(text, size) + height * 0.6))
		left += (width - wide) / 2
		return self.drawPlate(left, top, wide, height, corner) + self.letters.center(text, (left + height * 0.18, top, wide - height * 0.36, height), size, WHITE)

	def drawBeside(self, first, second, box, size, corner):
		"""The second word on a golden field at the right."""
		left, top, width, height = box
		wide = [self.letters.getWidth(x, size) for x in (first, second)]
		gap = height * (0.2 if sum(wide) + height * 0.8 <= width else 0.12)
		factor = min(1, (width - 4 * gap) / sum(wide))
		wide = [x * factor + 2 * gap for x in wide]
		left += (width - sum(wide)) / 2
		middle, right, bottom = left + wide[0], left + sum(wide), top + height
		field = f'<path d="M{middle:.1f} {top}H{right - corner:.1f}Q{right:.1f} {top} {right:.1f} {top + corner:g}V{bottom - corner:g}Q{right:.1f} {bottom} {right - corner:.1f} {bottom}H{middle:.1f}Z" fill="{GOLD}"/>'
		return self.drawPlate(left, top, sum(wide), height, corner) + field + self.letters.center(first, (left + gap, top, wide[0] - 2 * gap, height), size * factor, WHITE) + self.letters.center(second, (middle + gap, top, wide[1] - 2 * gap, height), size * factor, DARK)

	def drawBelow(self, first, second, box, size, corner):
		"""The second word on a white field at the bottom."""
		left, top, width, height = box
		wide = min(width, max(self.letters.getWidth(first, size * 0.8), self.letters.getWidth(second, size * 0.55)) + height * 0.5)
		left += (width - wide) / 2
		edge, right, bottom = top + height * 0.58, left + wide, top + height
		field = f'<path d="M{left:.1f} {edge:.1f}H{right:.1f}V{bottom - corner:g}Q{right:.1f} {bottom} {right - corner:.1f} {bottom}H{left + corner:.1f}Q{left:.1f} {bottom} {left:.1f} {bottom - corner:g}Z" fill="{WHITE}"/>'
		inside = height * 0.16
		return self.drawPlate(left, top, wide, height, corner) + field + self.letters.center(first, (left + inside, top + height * 0.04, wide - 2 * inside, height * 0.54), size * 0.8, WHITE) + self.letters.center(second, (left + inside, edge, wide - 2 * inside, height * 0.42), size * 0.55, DARK)

	def drawRating(self, name, text, box, corner):
		left, top, width, height = box
		wide = height if width < 2 * height else min(width, height * 1.7)
		left += (width - wide) / 2
		if name in FSK:
			ground, color = FSK[name]
			sign = f'<rect x="{left:g}" y="{top:g}" width="{wide:g}" height="{height:g}" rx="{corner:g}" fill="{ground}"/>'
			sign += self.letters.center("FSK", (left, top + height * 0.08, wide, height * 0.26), height * 0.27, color) + self.letters.center(text, (left, top + height * 0.34, wide, height * 0.58), height * 0.66, color)
		else:
			sign = self.drawPlate(left, top, wide, height, corner)
			first, x, second = text.partition("-")
			if second:
				sign += self.letters.center(first, (left, top + height * 0.12, wide, height * 0.3), height * 0.32, WHITE) + self.letters.center(second, (left + 6, top + height * 0.42, wide - 12, height * 0.48), height * 0.5, WHITE)
			else:
				sign += self.letters.center(text, (left + 7, top, wide - 14, height), height * (0.42 if len(text) > 2 else 0.55), WHITE)
		return sign

	def make(self):
		for skin, kinds in SIZES.items():
			folder = join(SKINS, skin, "icons")
			makedirs(folder, exist_ok=True)
			for kind, (width, height, high) in kinds.items():
				box = 0, (height - high) / 2, width, high
				size, corner = high * 0.58, high * 0.16
				for name, text in SIGNS[kind]:
					if kind == "rated":
						sign = self.drawRating(name, text, box, corner)
					elif "|" in text:
						sign = self.drawBeside(*text.split("|"), box, size, corner)
					elif "/" in text:
						sign = self.drawBelow(*text.split("/"), box, size, corner)
					else:
						sign = self.drawOne(text, box, size, corner)
					write(join(folder, f"{kind}-{name}.svg"), (width, height), sign)

	def setSkins(self):
		"""Writes the files into the skins."""
		for path in glob(join(SKINS, "*", "skin.xml")):
			skin = path.replace("\\", "/").split("/")[-2]
			source = SOURCES.get(skin, skin if skin in SIZES else "default_FHD")
			with open(path, encoding="utf-8", newline="") as handle:
				content = handle.read()
			for widget, kind in WIDGETS.items():
				if kind in SIZES[source]:
					names = ",".join(f"{BOX}/{source}/icons/{kind}-{x}.svg" for x, y in SIGNS[kind])
					content = reCompile(rf'(<widget name="{widget}"[^>]*pixmaps=")[^"]*').sub(rf"\g<1>{names}", content)
			with open(path, "w", encoding="utf-8", newline="") as handle:
				handle.write(content)


if __name__ == "__main__":
	maker = BadgeMaker()
	maker.make()
	maker.setSkins()
