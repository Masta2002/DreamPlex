#!/usr/bin/env python3
"""Draws the simple pictures of the skins as SVG: keys, stars, dots, arrows, bars.

The skins are made for 1920x1080, resolution and scale in the skin.xml make
enigma2 fit them to the box. It does not scale the pictures of the selected row
and of a PositionGauge, but it enlarges each SVG below a folder "skin_default"
by itself: these are there, with a width and height for 1280x720. enigma2 reads
them with nanosvg: shapes and gradients only, no <use>, no filter, no text.

Run it after a change here, new_skins.py takes drawBar and fillBar from it.
"""
from math import cos, pi, sin
from os import makedirs
from os.path import basename, dirname, join
from re import compile as reCompile

SKINS = join(dirname(dirname(__file__)), "src", "DreamPlex", "skins")


OWN_SIZE = ("focus_", "knob", "movieprogressbar.", "SelectionBar", "MenuSelectionBar")  # enigma2 does not scale these


def write(path, size, body, defs=""):
	width, height = size
	shown = f'width="{width}" height="{height}"'
	if basename(path).startswith(OWN_SIZE):
		path = join(dirname(path), "skin_default", basename(path))
		shown = 'width="{}" height="{}"'.format(*(f"{x / 1.5:.4f}".rstrip("0").rstrip(".") for x in size))
	makedirs(dirname(path), exist_ok=True)
	with open(path, "w", encoding="utf-8", newline="\n") as handle:
		handle.write(f'<svg xmlns="http://www.w3.org/2000/svg" {shown} viewBox="0 0 {width} {height}">{defs}{body}</svg>\n')


def fit(skin):
	"""@return: the skin.xml with all that enigma2 needs to scale it, also when some of it is there already"""
	def scale(match):
		element = match[0]
		if " scale=" in element or 'name="rating_stars"' in element:
			return element
		return reCompile(r'(\spixmaps?="[^"]*"|\sname="(?:btn_(?:red|green|yellow|blue)|casePic)")').sub(r'\1 scale="1"', element, count=1)

	skin = reCompile(r'(<screen\b(?![^>]*\sresolution=)[^>]*\sname="DPS_[^">]*")').sub(r'\1 resolution="1920,1080"', skin)
	skin = reCompile(r'(\s(?:selectionPixmap|pointer)="[^":]*/)(?<!skin_default/)([^/":]+)(?=[":])').sub(r"\1skin_default/\2", skin)
	return reCompile(r'<(?:ePixmap|widget)\b[^>]*>').sub(scale, skin)


def gradient(name, line, *stops):
	"""line: x1, y1, x2, y2 in the picture, stops: (0..1, color)"""
	x1, y1, x2, y2 = line
	colors = "".join(f'<stop offset="{place}" stop-color="{color}"/>' for place, color in stops)
	return f'<defs><linearGradient id="{name}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{colors}</linearGradient></defs>'


def toHex(color):
	return "#%02x%02x%02x" % tuple(color[:3])


def drawBar(path, size, color, ground):
	"""For the selected row, fades out to the right. Enigma2 leaves out what is half transparent, so it is mixed with the ground here."""
	width, height = size
	left, right = (toHex([int(under + (over - under) * x / 255) for over, under in zip(color, ground)]) for x in (130, 30))
	write(path, size, f'<rect width="{width}" height="{height}" fill="url(#a)"/><rect width="6" height="{height}" fill="{toHex(color)}"/>', gradient("a", (0, 0, width, 0), (0, left), (1, right)))


def fillBar(path, size, color):
	write(path, size, f'<rect width="{size[0]}" height="{size[1]}" fill="{toHex(color)}"/>')


class Shapes:
	BRIGHT, DARK = "five_stars_bright.svg", "five_stars_dark.svg"
	YOUPLEX = {  # arrow, light and dark edge of a bar
		"Blue": ("#0a78b4", "#4eb5eb", "#0a6494"),
		"Green": ("#0a7800", "#57ba00", "#0e7104"),
		"Purple": ("#6e2fdc", "#8445f2", "#6a2bd8"),
		"Red": ("#ff0000", "#fa1a1a", "#740000"),
	}

	def make(self):
		self.makeDefault()
		self.makeBlueMod()
		self.makeDots("Plex_Experience_FHD", 26, "#0963b8", "#1878dc")
		self.makeYouPlex()
		self.makePlexExperience()

	def makeProgress(self, folder, size, light, dark):
		"""The way of the title in four parts."""
		width, height = size
		lines = "".join(f'<rect x="{width * x // 4 - 1}" width="3" height="{height}" fill="#000000"/>' for x in (1, 2, 3))
		write(join(folder, "movieprogressbar.svg"), size, f'<rect y="0.5" width="{width}" height="{height - 1}" rx="4" fill="url(#a)"/>{lines}', gradient("a", (0, 0, 0, height), (0, light), (1, dark)))

	def makePlexExperience(self):
		folder = join(SKINS, "Plex_Experience_FHD")
		self.makeProgress(join(folder, "osd"), (1185, 17), "#61bdee", "#0b6b9d")
		for width in (744, 940):
			ground = gradient("a", (0, 0, width, 0), (0, "#294856"), (0.25, "#3e606c"), (0.6, "#294856"), (0.8, "#14303b"), (1, "#0c141a"))
			ground += gradient("b", (0, 0, width, 0), (0, "#14384a"), (0.6, "#0f2a36"), (1, "#070c10")) + gradient("c", (0, 0, 0, 30), (0, "#ffffff"), (1, "#808080"))
			body = f'<rect width="{width}" height="61" fill="url(#b)"/><rect width="{width}" height="31" fill="url(#a)"/><rect width="{width * 2 // 3}" height="31" fill="url(#c)" opacity="0.08"/><rect y="60" width="{width}" height="1" fill="#24292f"/>'
			write(join(folder, "images", f"SelectionBar-{width}.svg"), (width, 61), body, ground)

	def getStars(self, count, first, pitch, middle, radius, inner, style):
		points = []
		for star in range(count):
			corners = [(radius if x % 2 == 0 else radius * inner, -pi / 2 + x * pi / 5) for x in range(10)]
			points.append(" ".join(f"{first + star * pitch + x * cos(y):.2f},{middle + x * sin(y):.2f}" for x, y in corners))
		return "".join(f'<polygon points="{x}" {style}/>' for x in points)

	def makeDots(self, skin, size, color, startedColor=None):
		"""seen, started and unseen in the lists"""
		middle, radius = size / 2, size / 2 - 0.5
		startedColor = startedColor or color
		ring = f'<circle cx="{middle}" cy="{middle}" r="{radius - 0.5}" fill="none" stroke="%s" stroke-width="1.2"/>'
		for name, body in (
			("seen", f'<circle cx="{middle}" cy="{middle}" r="{radius}" fill="{color}"/>'),
			("started", ring % startedColor + f'<path d="M{middle} 0.5 A{radius} {radius} 0 0 0 {middle} {size - 0.5} Z" fill="{startedColor}"/>'),
			("unseen", ring % color),
		):
			write(join(SKINS, skin, "icons", f"{name}.svg"), (size, size), body)

	def makeDefault(self):
		folder = join(SKINS, "default_FHD")
		for name, color in (("red", "#eb0000"), ("green", "#00eb00"), ("yellow", "#ebeb00"), ("blue", "#0000eb")):
			write(join(folder, "buttons", f"btn_{name}.svg"), (30, 40), f'<polygon points="4.3,5 19.3,5 28,18.3 17.6,35 2.7,35 13.2,18.3" fill="{color}"/>')
		self.makeDots("default_FHD", 24, "#ffffff")
		size = (120, 24)
		write(join(folder, "icons", self.BRIGHT), size, self.getStars(5, 10.8, 24, 12.2, 10.6, 0.5, 'fill="url(#a)"'), gradient("a", (0, 2, 0, 21), (0, "#cccccc"), (1, "#ffffff")))
		write(join(folder, "icons", self.DARK), size, self.getStars(5, 10.8, 24, 12.2, 10.6, 0.52, 'fill="url(#a)" stroke="#8c8c8c" stroke-width="0.8"'), gradient("a", (0, 2, 0, 21), (0, "#000000"), (1, "#2d2d2d")))
		images = join(folder, "images")
		write(join(images, "focus_list.svg"), (950, 55), '<rect width="950" height="55" fill="#ba7a00"/><rect y="2" width="950" height="51" fill="#ac6d00"/><rect width="35" height="55" fill="#232323"/>')
		write(join(images, "focus_settings.svg"), (1900, 40), '<rect width="1900" height="40" fill="#c0800a"/><rect y="2" width="1900" height="36" fill="#ac6d00"/>')

	def makeBlueMod(self):
		folder = join(SKINS, "BlueMod_FHD")
		size = (180, 36)
		write(join(folder, "icons", self.BRIGHT), size, self.getStars(5, 15.4, 31.4, 17.8, 17, 0.54, 'fill="url(#a)" stroke="#000000" stroke-width="0.8"'), gradient("a", (0, 1, 0, 32), (0, "#ffef9a"), (0.35, "#fbc050"), (0.55, "#f9a51a"), (1, "#ffff00")))
		write(join(folder, "icons", self.DARK), size, self.getStars(5, 15.4, 31.4, 17.8, 16.6, 0.54, 'fill="none" stroke="#000000" stroke-width="2.4"') + self.getStars(5, 15.4, 31.4, 17.8, 16.4, 0.54, 'fill="none" stroke="#d3a017" stroke-width="1.2"'))
		images = join(folder, "images")
		write(join(images, "focus_list.svg"), (950, 45), '<rect width="950" height="45" fill="#00318e"/><rect y="1" width="950" height="43" fill="#001235"/><rect width="34" height="45" fill="#000a1f"/>')
		write(join(images, "focus_settings.svg"), (1860, 52), '<rect width="1860" height="52" fill="#003290"/><rect y="1" width="1860" height="50" fill="#001235"/>')

	def makeYouPlex(self):
		stars = (("bright", 1), ("dark", 0.3))
		for name, (color, light, dark) in self.YOUPLEX.items():
			folder = join(SKINS, f"YouPlex-{name}_FHD")
			for direction, size, places in (("up", (50, 32), ((8, 23), (23, 8), (38, 23))), ("down", (50, 32), ((8, 8), (23, 23), (38, 8))), ("left", (32, 50), ((23, 8), (8, 23), (23, 38))), ("right", (32, 50), ((8, 8), (23, 23), (8, 38)))):
				body = "".join(f'<circle cx="{x + 1}" cy="{y + 1}" r="7.6" fill="#101820" fill-opacity="0.7"/><circle cx="{x}" cy="{y}" r="7.2" fill="{color}"/>' for x, y in places)
				write(join(folder, "icons", f"arrow-{direction}.svg"), size, body)
			fill = gradient("a", (0, 0, 0, 50), (0, light), (1, dark))
			write(join(folder, "selectionbars", "MenuSelectionBar_H50x590.svg"), (590, 50), '<rect width="590" height="50" fill="url(#a)"/><polygon points="9,14 25,25 9,36" fill="#ffffff"/>', fill)
			write(join(folder, "selectionbars", "SelectionBar_H50x1160.svg"), (1160, 50), '<rect width="1160" height="50" fill="url(#a)"/>', fill)
			self.makeProgress(join(folder, "images"), (1367, 17), light, dark)
		folder = join(SKINS, "YouPlex-Blue_FHD")
		for name, strength in stars:
			write(join(folder, "icons", f"five_stars_{name}.svg"), (315, 32), self.getStars(10, 15.7, 31.4, 17, 16.6, 0.43, f'fill="url(#a)" opacity="{strength}"'), gradient("a", (0, 1, 0, 30), (0, "#47b2ea"), (1, "#1177ad")))
		for name, light, color in (("red", "#ff5050", "#eb0000"), ("green", "#6ab83a", "#268200"), ("yellow", "#ffe83c", "#d7b90f"), ("blue", "#50aaff", "#0a69c8")):
			body = f'<circle cx="17.5" cy="18.5" r="16.5" fill="{color}" fill-opacity="0.2"/><circle cx="17.5" cy="16.8" r="15" fill="#000000"/><circle cx="17.5" cy="16.8" r="12.3" fill="url(#a)"/>'
			write(join(folder, "buttons", f"btn_{name}.svg"), (35, 35), body, gradient("a", (8, 6, 16, 16), (0, light), (1, color)))


if __name__ == "__main__":
	Shapes().make()
