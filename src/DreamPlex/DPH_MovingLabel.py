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

		highlighted = parseColor(self.highlightedColor)
		normal = parseColor(self.normalColor)

		for i in range(-depth, depth + 1):
			name = self.getName(i)
			self[name] = MultiColorLabel()
			self[name].foreColors = [highlighted, normal]
			self[name].show()

	def getName(self, position):
		return f"{position:+d}" if position else "0"

	def refreshOrientationHorMenu(self, value=None):
		printl(f"value: {value}", self, "D")

		if value == 1:
			self["menu"].selectNext()
		elif value == -1:
			self["menu"].selectPrevious()

		content = self["menu"].list
		count = len(content)
		for i in range(-self.depth, self.depth + 1) if count else ():
			self[self.getName(i)].setText(content[(self["menu"].index + i) % count][0])
		if not count:
			self["0"].setText(_("no Data"))
		self["0"].setForegroundColorNum(0)

		self.hideUnusedElementsFromMenu(count)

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
