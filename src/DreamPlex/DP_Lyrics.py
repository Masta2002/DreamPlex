"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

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
from re import compile as reCompile
from xml.etree.ElementTree import fromstring, ParseError

from enigma import eTimer

from Components.Label import Label
from Screens.Screen import Screen

from . import _


class LyricsText:
	"""The words of a song: as xml, with times in brackets (lrc), or only the text."""

	TIME = reCompile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
	REMARK = reCompile(r"^\[[a-z]+:.*\]$")

	def __init__(self, data):
		text = data.decode("utf-8", "replace").lstrip("\ufeff").strip() if isinstance(data, bytes) else data or ""
		self.lines = self.readXml(text) if text.startswith("<") else self.readLines(text)  # (second or None, text)
		self.hasTimes = bool(self.lines) and all(x[0] is not None for x in self.lines)

	def readXml(self, text):
		try:
			tree = fromstring(text)
		except ParseError:
			return []
		lines, before = [], None
		for line in tree.iter("Line"):
			spans = list(line.iter("Span"))
			start = next((x.get("startOffset") for x in [line] + spans if (x.get("startOffset") or "").isdigit()), None)
			if start is not None:
				before = int(start) / 1000
			lines.append((before, "".join(x.get("text") or "" for x in spans) or line.get("text") or ""))
		# an empty line often has no time: it is sung with the one before
		return [(0 if x is None and before is not None else x, y) for x, y in lines]

	def readLines(self, text):
		timed, plain = [], []
		for line in text.splitlines():
			words = self.TIME.sub("", line).strip()
			times = self.TIME.findall(line)
			timed += [(int(minutes) * 60 + float(seconds.replace(":", ".")), words) for minutes, seconds in times]
			if not times and not self.REMARK.match(words):
				plain.append((None, words))
		return sorted(timed, key=lambda x: x[0]) if timed else plain

	def getIndex(self, position, duration):
		"""@return: the line that is sung, -1 before the first. Without times it is only as far as the song is"""
		if self.hasTimes:
			return sum(1 for x in self.lines if x[0] <= position) - 1
		return min(len(self.lines) - 1, int(position * len(self.lines) / duration)) if duration and self.lines else 0


class DPS_Lyrics(Screen):
	"""
	The words of a song, over the player of the music.

	For skinners: "line0" ... "line8" (Label), "line4" is the one that is sung.
	"""

	LINES = 9

	def buildSkin(self):
		rows = "".join(f"""
		<widget name="line{x}" position="20,{15 + x * 46}" size="860,46" font="Regular;{30 if x == self.LINES // 2 else 24}" foregroundColor="{'#00ffffff' if x == self.LINES // 2 else '#00909090'}" backgroundColor="#30101010" halign="center" valign="center" noWrap="1" />""" for x in range(self.LINES))
		return f"""
	<screen name="DPS_Lyrics" position="190,60" size="900,444" flags="wfNoBorder" backgroundColor="#30101010" resolution="1280,720" zPosition="50">{rows}
	</screen>"""

	def __init__(self, session, getPosition, getDuration):
		self.skin = self.buildSkin()
		Screen.__init__(self, session)
		self.getPosition, self.getDuration = getPosition, getDuration
		self.text = None
		self.index = None
		for index in range(self.LINES):
			self[f"line{index}"] = Label("")
		self.timer = eTimer()
		self.timer.callback.append(self.follow)
		self.onHide.append(self.timer.stop)

	def showText(self, message):
		self.text = self.index = None
		self.timer.stop()
		for index in range(self.LINES):
			self[f"line{index}"].setText(message if index == self.LINES // 2 else "")

	def setData(self, data):
		self.text, self.index = LyricsText(data), None
		if self.text.lines:
			self.timer.start(300, False)
			self.follow()
		else:
			self.showText(_("There are no lyrics for this song."))

	def follow(self):
		index = self.text.getIndex(self.getPosition() or 0, self.getDuration() or 0)
		if index != self.index:
			self.index = index
			for row in range(self.LINES):
				line = index + row - self.LINES // 2
				self[f"line{row}"].setText(self.text.lines[line][1] if 0 <= line < len(self.text.lines) else "")
