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

from Components.Label import MultiColorLabel
from skin import parseColor
from .__common__ import printl2 as printl
from .DPH_Singleton import Singleton
from . import _  # _ is translation


class DPH_HorizontalMenu:
	highlightedColor = "#e69405"
	normalColor = "#ffffff"

	def setHorMenuElements(self, depth):
		self.depth = depth

		self.setRangeList()

		highlighted = parseColor(self.highlightedColor)
		normal = parseColor(self.normalColor)

		for i in self.rangeList:
			self[str(i)] = MultiColorLabel()
			self[str(i)].foreColors = [highlighted, normal]
			self[str(i)].show()

	def setRangeList(self):
		rangeList = []
		for i in range(1, (self.depth + 1)):
			rangeList.append(f"-{i}")
			rangeList.append(f"+{i}")

		rangeList.append("0")

		self.rangeList = rangeList

	def translateNames(self):
		for i in self.rangeList:
			self.translatePositionToName(int(i), str(i))

	def refreshOrientationHorMenu(self, value=None):
		printl(f"value: {value}", self, "D")

		if value == 1:
			self["menu"].selectNext()
		elif value == -1:
			self["menu"].selectPrevious()

		content = self["menu"].list
		count = len(content)
		for i in range(-self.depth, self.depth + 1) if count else ():
			self[self.translatePositionToName(i)].setText(content[(self["menu"].index + i) % count][0])
		if not count:
			self[self.translatePositionToName(0)].setText(_("no Data"))
		self[self.translatePositionToName(0)].setForegroundColorNum(0)

		self.hideUnusedElementsFromMenu(count)

		return True

	_translatePositionToName = {}

	def translatePositionToName(self, name, value=None):
		if value is None:
			return self._translatePositionToName[name]
		else:
			self._translatePositionToName[name] = value

	def initMenu(self):
		tree = Singleton().getSkinParamsInstance()

		for menuScreen in tree.findall('menuScreen'):
			name = str(menuScreen.get('name'))

			if name == self.screenName:
				myType = str(menuScreen.get('type'))
				if myType == "horizontal":
					self.g_horizontal_menu = True
					self.highlightedColor = str(menuScreen.get('highlighted'))
					self.normalColor = str(menuScreen.get('normal'))

	def hideUnusedElementsFromMenu(self, count):
		"""A short menu stands there once, not with an entry at both ends."""
		for i in range(1, self.depth + 1):
			for name, wanted in ((f"-{i}", 2 * i < count), (f"+{i}", 2 * i <= count)):
				if wanted:
					self[name].show()
				else:
					self[name].hide()
