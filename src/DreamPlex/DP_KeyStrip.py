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
from re import compile as reCompile
from time import monotonic

from enigma import ePoint, eSize, loadSVG

from Components.Pixmap import Pixmap
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

from .DPH_Common import getMilliseconds, printl2 as printl


class KeyStrip:
	"""
	The keys that do something on a screen besides the coloured ones, as small
	pictures side by side at the right end of a place in the skin.
	"""

	FOLDER = resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex/skins/default_FHD/icons")
	PATH = "/tmp/dreamplex-keys.svg"
	ORDER = ("groups", "ok", "play", "menu", "info", "video", "audio", "text", "exit", "digits", "scroll", "channel")  # the last one stands beside the numbers of the levels
	HEIGHT, GAP = 40, 9  # as the pictures were drawn
	PICTURE = reCompile(r'<svg [^>]*viewBox="0 0 (\d+) \d+">(.*)</svg>')

	def __init__(self):
		self.pictures = {}

	def getPicture(self, name):
		"""@return: width and shapes"""
		if name not in self.pictures:
			with open(join(self.FOLDER, f"key-{name}.svg"), encoding="utf-8") as handle:
				width, shapes = self.PICTURE.search(handle.read()).groups()
			self.pictures[name] = int(width), shapes
		return self.pictures[name]

	def getSvg(self, names, width, height):
		pictures = [self.getPicture(x) for x in self.ORDER if x in names]
		total = sum(x[0] + self.GAP for x in pictures) - self.GAP
		factor = min(height / self.HEIGHT, width / max(1, total))
		left, top, parts = width - total * factor, (height - self.HEIGHT * factor) / 2, []
		for wide, shapes in pictures:
			parts.append(f'<g transform="translate({left:.2f} {top:.2f}) scale({factor:.4f})">{shapes}</g>')
			left += (wide + self.GAP) * factor
		return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{"".join(parts)}</svg>'

	def load(self, names, width, height):
		picture = None
		try:
			with open(self.PATH, "w", encoding="utf-8") as handle:
				handle.write(self.getSvg(names, width, height))
			picture = loadSVG(self.PATH, 0)  # 0: not from the memory of enigma2, see DP_Shade.py
		except OSError as e:
			printl(f"no keys: {e}", self, "W")
		return picture


keyStrip = KeyStrip()


class ShowsKeys:
	"""
	For skinners: "keys" (Pixmap, alphatest="blend"), a place in the bottom line
	for the pictures of the keys, they stand at its right end.
	The places of the coloured keys are filled without gaps: when one of them has
	nothing to do, the next ones of its row or column take its place.
	"""

	footerKeys = ("ok", "exit")
	keysOnScreen = None
	buttonGroups = ()

	def __new__(cls, *args, **kwargs):
		screen = super().__new__(cls)
		screen.beginOfOpening = monotonic()  # before the first line of any __init__()
		return screen

	def logOpening(self):
		printl(f"open after {getMilliseconds(self.beginOfOpening)}", self, "D")

	def initKeys(self):
		self["keys"] = Pixmap()
		self.onLayoutFinish.append(self.showKeys)
		self.onLayoutFinish.append(self.findButtons)
		self.onLayoutFinish.append(self.logOpening)

	def getButton(self, color):
		"""@return: picture and text of a key, widgets btn_ or drawn from the source key_"""
		found = [self[x] for x in (f"btn_{color}", f"btn_{color}Text") if x in self]
		if not found and f"key_{color}" in self:
			source = self[f"key_{color}"]
			found = [x for x in self.renderer if x.source is not source and getattr(x.source, "source", None) is source]
			found += [x for x in self.renderer if x.source is source]
		return found if len(found) == 2 and all(x.instance for x in found) else None

	def findButtons(self):
		"""Remember where the skin has the coloured keys, those with the text at the same side belong together."""
		groups = {}
		for color in ("red", "green", "yellow", "blue"):
			button = self.getButton(color)
			if button:
				picture, text = button
				(left, top), (textLeft, textTop) = picture.getPosition(), text.getPosition()
				size = text.instance.size()
				place = (top, left, textTop, textLeft, size.width(), size.height())
				groups.setdefault(textLeft > left, []).append((place, color, picture, text))
				picture.onVisibilityChange.append(self.joinButtons)
		self.buttonGroups = [sorted(x, key=lambda x: x[0]) for x in groups.values()]
		self.joinButtons()

	def joinButtons(self, visible=None):
		for group in self.buttonGroups:
			shown = [x for x in group if x[2].getVisible()]
			for (top, left, textTop, textLeft, width, height), (place, color, picture, text) in zip([x[0] for x in group], shown):
				picture.instance.move(ePoint(left, top))
				text.instance.move(ePoint(textLeft, textTop))
				text.instance.resize(eSize(width, height))

	def getFooterKeys(self):
		"""@return: names of KeyStrip.ORDER, what does something now"""
		return self.footerKeys

	def showKeys(self):
		instance = self["keys"].instance
		names = tuple(self.getFooterKeys())
		if instance is not None and names != self.keysOnScreen:  # a skin may do without
			size = instance.size()
			picture = keyStrip.load(names, size.width(), size.height()) if size.width() > 0 else None
			if picture is not None:
				self.keysOnScreen = names
				instance.setPixmap(picture)
