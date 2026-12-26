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
from enigma import getDesktop

from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.config import config
from Screens.Screen import ScreenSummary


class DisplayLayout:
	"""
	What DreamPlex shows on the display of the receiver, made for the size of
	it: with a poster on the large ones in colour, only text on the small ones.
	"""

	DISPLAY = 1  # number of its desktop
	WHITE, GREY, ORANGE = 'foregroundColor="#00ffffff"', 'foregroundColor="#00b0b0b0"', 'foregroundColor="#00e69405"'

	def getSize(self):
		"""@return: (0, 0) without a display"""
		size = getDesktop(self.DISPLAY).size() if getDesktop(self.DISPLAY) is not None else None
		return (size.width(), size.height()) if size is not None else (0, 0)

	def isWanted(self):
		return config.plugins.dreamplex.displaySkin.value and min(self.getSize()) > 0

	def isLarge(self, width, height):
		return width >= 220 and height >= 170

	def getText(self, kind, name, box, size, more=""):
		x, y, width, height = box
		return f'<widget {kind}="{name}" position="{x},{y}" size="{width},{height}" font="Regular;{size}" {more}'

	def getClock(self, box, size, more):
		return self.getText("source", "global.CurrentTime", box, size, f'render="Label" {more}><convert type="ClockToText">Default</convert></widget>')

	def getPlayed(self, box, size, more):
		return self.getText("source", "session.CurrentService", box, size, f'render="Label" {more}><convert type="ServicePosition">Remaining</convert></widget>')

	def getBar(self, box, more):
		x, y, width, height = box
		return f'<widget source="session.CurrentService" render="Progress" position="{x},{y}" size="{width},{height}" borderWidth="1" {more}><convert type="ServicePosition">Position</convert></widget>'

	def buildSkin(self, name, isPlayer):
		width, height = self.getSize()
		large = self.isLarge(width, height)
		rows = self.getLarge(width, height, isPlayer) if large else self.getSmall(width, height, isPlayer)
		return f'<screen name="{name}" position="0,0" size="{width},{height}" backgroundColor="#00000000" flags="wfNoBorder">{"".join(rows)}</screen>'

	def getLarge(self, width, height, isPlayer):
		margin = height // 30
		posterHeight = min(height - 2 * margin, int(width * 0.36 * 1.5))
		posterWidth = posterHeight * 2 // 3
		left = posterWidth + 2 * margin
		textWidth = width - left - margin
		small, line = height // 12, height // 9
		bottom = height - margin - line
		barTop = bottom - margin - height // 24
		infoTop = (barTop if isPlayer else bottom) - margin - 2 * line
		rows = [f'<widget name="poster" position="{margin},{(height - posterHeight) // 2}" size="{posterWidth},{posterHeight}" scale="1" />']
		rows.append(self.getText("name", "title", (left, margin, textWidth, infoTop - 2 * margin), height // 9, f'{self.WHITE} verticalAlignment="top" />'))
		rows.append(self.getText("name", "info", (left, infoTop, textWidth, 2 * line), small, f'{self.GREY} verticalAlignment="center" />'))
		half = textWidth // 2
		if isPlayer:
			rows.append(self.getBar((left, barTop, textWidth, height // 24), self.ORANGE))
			rows.append(self.getPlayed((left + half, bottom, textWidth - half, line), small, f'{self.WHITE} horizontalAlignment="right" verticalAlignment="center"'))
		rows.append(self.getClock((left, bottom, half, line), small, f'{self.ORANGE} verticalAlignment="center"'))
		return rows

	def getSmall(self, width, height, isPlayer):
		"""One colour or few: no grey, and as large as it goes."""
		line = max(10, height // 4)
		bar = max(3, height // 16) if isPlayer else 0
		textHeight = height - line - (bar + 2 if bar else 0)
		# two lines of the title where they can be read
		size = max(10, textHeight // (2 if textHeight >= 30 else 1) * 4 // 5)
		rows = [self.getText("name", "title", (0, 0, width, textHeight), size, 'horizontalAlignment="center" verticalAlignment="center" />')]
		half = width // 2
		if isPlayer:
			rows.append(self.getBar((0, textHeight + 1, width, bar), ""))
			rows.append(self.getPlayed((half, height - line, width - half, line), line * 4 // 5, 'horizontalAlignment="right" verticalAlignment="center"'))
		rows.append(self.getClock((0, height - line, half if isPlayer else width, line), line * 4 // 5, f'horizontalAlignment="{"left" if isPlayer else "center"}" verticalAlignment="center"'))
		return rows


displayLayout = DisplayLayout()


class DPS_DisplayTitle(ScreenSummary):
	"""
	The title that is selected. For skinners: "poster" (Pixmap), "title" and
	"info" (Label); a skin has to be made for the display (id="1").
	"""

	IS_PLAYER = False

	def __init__(self, session, parent):
		from .DP_Wall import PictureLoader  # the wall imports this module
		ScreenSummary.__init__(self, session, parent)
		self.updateSkinName()
		self.skin = displayLayout.buildSkin(self.__class__.__name__, self.IS_PLAYER)
		self["poster"] = Pixmap()
		self["title"] = Label("")
		self["info"] = Label("")
		self.source = parent
		self.pictures = PictureLoader(self, self.showPicture)
		self.onLayoutFinish.append(self.start)
		self.onClose.append(self.stop)

	def updateSkinName(self):
		"""Without the ScreenSummary of the image, that one would always be taken."""
		self.skinName = [self.__class__.__name__]

	def start(self):
		self.source.onDisplay.append(self.showTitle)
		self.showTitle(self.source.displayData)

	def stop(self):
		self.pictures.close()
		if self.showTitle in (getattr(self.source, "onDisplay", None) or []):  # the screen may be gone already
			self.source.onDisplay.remove(self.showTitle)

	def showTitle(self, data):
		from .DP_Wall import titleTexts
		self.pictures.clear()
		self["poster"].hide()
		self["title"].setText(titleTexts.getFullName(data) if data else self.source.getTitle())
		self["info"].setText(titleTexts.getInfo(data) if data else "")
		instance = self["poster"].instance
		if data and instance is not None:  # the small ones have none
			self.pictures.add("poster", data, "poster", instance.size().width(), instance.size().height())

	def showPicture(self, name, picture):
		self[name].instance.setPixmap(picture)
		self[name].show()


class DPS_DisplayPlayer(DPS_DisplayTitle):
	"""The title that is playing. For skinners: as DPS_DisplayTitle."""

	IS_PLAYER = True


class ShowsOnDisplay:
	"""For a screen with titles: it says which one, the display shows it if that is wanted."""

	displayData = None
	DISPLAY_SCREEN = DPS_DisplayTitle

	def initDisplay(self):
		self.onDisplay = []

	def showOnDisplay(self, data):
		self.displayData = data
		for show in self.onDisplay[:]:
			show(data)

	def createSummary(self):
		return self.DISPLAY_SCREEN if displayLayout.isWanted() else None
