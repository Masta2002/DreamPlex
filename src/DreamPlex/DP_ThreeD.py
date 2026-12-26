# -*- coding: utf-8 -*-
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
from os.path import exists
from re import IGNORECASE, compile as reCompile

from .__common__ import printl2 as printl


class ThreeD:
	"""
	Films with two pictures in one frame. The TV puts them together; for a
	menu that can be read the receiver has to draw it twice as well.
	"""

	OFF, SIDE_BY_SIDE, TOP_AND_BOTTOM = "off", "sbs", "tab"
	PATHS = (("/proc/stb/fb/3dmode", "/proc/stb/fb/3dmode_choices"), ("/proc/stb/fb/primary/3d", ""))
	# the names files usually have: Film.2013.1080p.3D.HSBS.mkv, Film 3D-HOU.mkv
	WORD_START, WORD_END = r"(?:^|[\s._\-\[(])", r"(?=$|[\s._\-\])])"

	def __init__(self):
		self.before = None
		self.sideBySide = reCompile(f"{self.WORD_START}(?:3d[\\s._-]?)?(?:h|half|full|f)?[\\s._-]?(?:sbs|side[\\s._-]by[\\s._-]side){self.WORD_END}", IGNORECASE)
		self.topAndBottom = reCompile(f"{self.WORD_START}(?:3d[\\s._-]?)?(?:(?:h|half|full|f)?[\\s._-]?(?:tab|top[\\s._-](?:and[\\s._-])?bottom|over[\\s._-]under)|(?:3d|h|half|full)[\\s._-]?ou){self.WORD_END}", IGNORECASE)
		self.any = reCompile(f"{self.WORD_START}(?:3d|(?:3d|h|half|full|f)[\\s._-]?(?:sbs|tab)|3d[\\s._-]?h?ou){self.WORD_END}", IGNORECASE)

	def getNames(self, data):
		"""Only the file counts: a folder "3D" says nothing about the kind and may hold other films too."""
		files = [x.get("file", "") for y in data.get("mediaDataArr") or [] for x in y.get("Parts") or []]
		return [x.replace("\\", "/").rpartition("/")[2].rpartition(".")[0] for x in files]

	def getMode(self, data):
		"""@return: "sbs", "tab", or "off" for a normal film"""
		mode = self.OFF
		for name in self.getNames(data):
			if self.any.search(name):
				# without the kind it is nearly always side by side
				mode = self.TOP_AND_BOTTOM if self.topAndBottom.search(name) else self.SIDE_BY_SIDE
				break
		return mode

	def getPath(self):
		return next((x for x in self.PATHS if exists(x[0])), None)

	def read(self, path):
		try:
			with open(path) as handle:
				return handle.read().strip()
		except OSError:
			return ""

	def getModes(self):
		"""@return: what the receiver can do, nothing without 3D"""
		path = self.getPath()
		modes = []
		if path:
			choices = self.read(path[1]).split() if path[1] else []
			modes = [x for x in (self.OFF, self.SIDE_BY_SIDE, self.TOP_AND_BOTTOM) if not choices or x in choices]
		return modes

	def set(self, mode):
		if mode in self.getModes():
			path = self.getPath()[0]
			if self.before is None:
				self.before = self.read(path) or self.OFF
			self.write(path, mode)

	def write(self, path, mode):
		try:
			with open(path, "w") as handle:
				handle.write(mode)
		except OSError as e:
			printl(f"{path}: {e}", self, "W")

	def restore(self):
		if self.before is not None:
			self.write(self.getPath()[0], self.before)
			self.before = None


threeD = ThreeD()
