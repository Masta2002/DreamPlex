"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Some of the code is from other plugins:
all credits to the coders :-)

DreamPlex Plugin is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 2 of the License, or
(at your option) any later version.

DreamPlex Plugin is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
"""
from os.path import join

from enigma import loadSVG

from .DPH_Common import printl2 as printl


class Shade:
	"""
	The ground of a page with a picture in its upper right corner, in the
	colours that the server has found in that picture. It lies in front of the
	picture and gets clear there, so the picture has no edge.
	"""

	FOLDER = "/tmp"
	CORNERS = ("topLeft", "topRight", "bottomLeft", "bottomRight")
	GROUND = ("16202c", "121a24", "0d1219", "0d1219")  # without colours of the server
	BRIGHTEST = 84  # of 255, white and grey letters are in front of it

	def getColors(self, data):
		"""@return: the colours of the corners, dark enough to be read on"""
		colors = []
		for name, ground in zip(self.CORNERS, self.GROUND):
			try:
				color = bytes.fromhex(str(data.get("colors", {}).get(name, ground)).lstrip("#"))
				assert len(color) == 3
			except (AssertionError, ValueError):
				color = bytes.fromhex(ground)
			factor = min(1, self.BRIGHTEST / max(1, *color))
			colors.append("#" + "".join(f"{int(x * factor):02x}" for x in color))
		return colors

	def getSvg(self, data, width, height):
		"""Four layers: the left side, what is below the picture, the corner on the right below, and the line with the clock above."""
		topLeft, topRight, bottomLeft, bottomRight = self.getColors(data)
		stops = {
			"a": ((0, topLeft, 1), (0.38, topLeft, 1), (0.54, topRight, 0.6), (0.72, topRight, 0.12), (1, topRight, 0.12)),
			"b": ((0, bottomLeft, 0), (0.3, bottomLeft, 0), (0.47, bottomLeft, 0.6), (0.62, bottomLeft, 1), (1, bottomLeft, 1)),
			"c": ((0, bottomRight, 0.95), (1, bottomRight, 0)),
			"d": ((0, topRight, 0.85), (0.05, topRight, 0.7), (0.14, topRight, 0))
		}
		inside = {name: "".join(f'<stop offset="{place}" stop-color="{color}" stop-opacity="{clear}"/>' for place, color, clear in x) for name, x in stops.items()}
		area = f'<rect width="{width}" height="{height}"'
		return (
			f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><defs>'
			f'<linearGradient id="a" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{width}" y2="0">{inside["a"]}</linearGradient>'
			f'<linearGradient id="b" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{height}">{inside["b"]}</linearGradient>'
			f'<radialGradient id="c" gradientUnits="userSpaceOnUse" cx="{width}" cy="{height}" r="{width * 6 // 10}">{inside["c"]}</radialGradient>'
			f'<linearGradient id="d" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{height}">{inside["d"]}</linearGradient>'
			f'</defs>{area} fill="url(#a)"/>{area} fill="url(#b)"/>{area} fill="url(#c)"/>{area} fill="url(#d)"/></svg>')

	def load(self, data, width, height):
		"""@return: the picture for a place of this size, half as large: the widget makes it fit"""
		path = join(self.FOLDER, "dreamplex-shade.svg")
		picture = None
		try:
			with open(path, "w", encoding="utf-8") as handle:
				handle.write(self.getSvg(data, width // 2, height // 2))
			picture = loadSVG(path, 0)  # 0: not from the memory of enigma2, which takes two pictures of the same second for one
		except OSError as e:
			printl(f"no ground: {e}", self, "W")
		return picture


shade = Shade()
