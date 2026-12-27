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
from datetime import datetime, timedelta
from os import replace
from os.path import exists
from struct import pack
from textwrap import wrap
from xml.sax.saxutils import quoteattr
from zlib import compress, crc32

from enigma import ePoint, eTimer, getDesktop, gFont

from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.Sources.Progress import Progress
from Components.Sources.StaticText import StaticText
from Screens.Screen import ScreenSummary

from . import _
from .DPH_Common import isScreenClosed, printl2 as printl


class DisplayBar:
	"""The colours of the progress bar, and the picture for the one with several."""

	COLORS = {"orange": "e69405", "red": "ff0000", "green": "00c000", "blue": "2a6bff", "yellow": "ffd800", "cyan": "00d0ff", "magenta": "ff40ff", "white": "ffffff"}
	GRADIENT = (0, 192, 0), (255, 216, 0), (255, 0, 0)

	def getAttributes(self, width, height):
		color = config.plugins.dreamplex.displayBarColor.value
		frame = config.plugins.dreamplex.displayBarFrame.value
		picture = self.getPicture(width, height) if color == "gradient" else None
		fill = self.COLORS.get(color, "00c000")
		border = {"white": "ffffff", "grey": "a0a0a0", "same": "ffffff" if color == "gradient" else fill}.get(frame)
		attributes = f'foregroundColor="#00{fill}" backgroundColor="#00202020"'
		attributes += f' borderWidth="1" borderColor="#00{border}"' if border else ' borderWidth="0"'
		return attributes + (f' pixmap="{picture}"' if picture else "")

	def getPicture(self, width, height):
		"""@return: path of a picture from green to red, the bar uncovers it from the left. None if it can not be written"""
		path = f"/tmp/dreamplex_bar_{width}x{height}.png"
		try:
			if not exists(path):
				with open(f"{path}.part", "wb") as handle:
					handle.write(self.drawGradient(width, height))
				replace(f"{path}.part", path)
		except OSError as error:
			printl(f"no picture for the bar: {error}", self, "W")
			path = None
		return path

	def drawGradient(self, width, height):
		"""@return: bytes of a PNG, Pillow is not on every receiver"""
		row = bytearray(b"\0")
		for x in range(width):
			part = x / max(1, width - 1) * (len(self.GRADIENT) - 1)
			index = min(int(part), len(self.GRADIENT) - 2)
			row += bytes(round(first + (second - first) * (part - index)) for first, second in zip(self.GRADIENT[index], self.GRADIENT[index + 1]))

		def getChunk(kind, data):
			return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

		return b"\x89PNG\r\n\x1a\n" + getChunk(b"IHDR", pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + getChunk(b"IDAT", compress(bytes(row) * height)) + getChunk(b"IEND", b"")


displayBar = DisplayBar()


class DisplayLayout:
	"""
	What DreamPlex shows on the display of the receiver, made for the size of
	it: with a picture on the large ones in colour, only text on the small ones.
	"""

	DISPLAY = 1  # number of its desktop
	WHITE, GREY, ORANGE = 'foregroundColor="#00ffffff"', 'foregroundColor="#00b0b0b0"', 'foregroundColor="#00e69405"'
	FONTS = {"normal": 1.0, "large": 1.3, "xlarge": 1.6, "xxlarge": 2.0}
	CHAR, LINE = 0.55, 1.2  # width of a letter and height of a line, in sizes of the font
	ROWS = 4

	titleBox = (0, 0, 0)  # width, height and size of the font of the title in the skin made last

	def getSize(self):
		"""@return: (0, 0) without a display"""
		size = getDesktop(self.DISPLAY).size() if getDesktop(self.DISPLAY) is not None else None
		return (size.width(), size.height()) if size is not None else (0, 0)

	def isWanted(self):
		return config.plugins.dreamplex.displaySkin.value and min(self.getSize()) > 0

	def isLarge(self, width, height):
		return width >= 220 and height >= 170

	def getRows(self, isPlayer):
		"""
		The column on the right.
		@return: list of (kind, size in percent), without a player only what is there without one
		"""
		settings = config.plugins.dreamplex
		rows = [(getattr(settings, f"displayRow{x}").value, int(getattr(settings, f"displayRowSize{x}").value)) for x in range(1, self.ROWS + 1)]
		return [x for x in rows if x[0] != "none" and (isPlayer or x[0] in ("clock", "date"))]

	def getLabel(self, kind):
		return {"clock": _("Time"), "date": _("Date"), "end": _("Ends at"), "remaining": _("Remaining"), "elapsed": _("Played"), "length": _("Length"), "percent": _("Done")}[kind]

	def getText(self, kind, name, box, size, more=""):
		x, y, width, height = box
		return f'<widget {kind}="{name}" position="{x},{y}" size="{width},{height}" font="Regular;{max(1, min(size, height))}" {more}'

	def getValue(self, kind, box, size, more):
		"""One of the times, see getLabel()."""
		if kind in ("clock", "date"):
			form = "Default" if kind == "clock" else "Format:%d.%m."
			text = self.getText("source", "global.CurrentTime", box, size, f'render="Label" noWrap="1" {more}><convert type="ClockToText">{form}</convert></widget>')
		else:
			text = self.getText("source", kind, box, size, f'render="Label" noWrap="1" {more} />')
		return text

	def getBar(self, box, more):
		x, y, width, height = box
		return f'<widget source="progress" render="Progress" position="{x},{y}" size="{width},{height}" {more} />'

	def getPictureBox(self, box):
		"""The place of the picture in the middle of a box, in its shape: enigma2 would stretch it."""
		x, y, width, height = box
		wide, high = (16, 9) if config.plugins.dreamplex.displayArt.value == "art" else (2, 3)
		pictureWidth = min(width, height * wide // high)
		pictureHeight = pictureWidth * high // wide
		return x + (width - pictureWidth) // 2, y + (height - pictureHeight) // 2, pictureWidth, pictureHeight

	def getPicture(self, box):
		x, y, width, height = self.getPictureBox(box)
		return f'<widget name="poster" position="{x},{y}" size="{width},{height}" scale="1" />'

	def getTitle(self, box, size, more):
		width, height = box[2:]
		size = max(1, min(size, int(height / self.LINE)))
		self.titleBox = (width, height, size)
		if config.plugins.dreamplex.displayLongTitles.value == "scroll":
			runs = int(config.plugins.dreamplex.displayRuns.value)
			if height < 2 * size * self.LINE:
				options, wrapped = "direction=left,step=3", 'noWrap="1"'
			else:
				options, wrapped = "direction=top,pause=1500,wrap=1", ""
				height = min(height, int(int(height / (size * self.LINE)) * size * self.LINE) + size // 8)  # no half line at the bottom
				box = (*box[:3], height)
			# the first of the runs is the text that stands still
			options = f"movetype=running,startpoint=0,steptime=60,startdelay=3000,always=0,{options},repeat={runs + 1 if runs else 0},oneshot=8000"
			text = self.getText("source", "titleText", box, size, f'render="RunningText" options="{options}" {wrapped} {more} backgroundColor="#00000000" transparent="1" />')
		else:
			text = self.getText("name", "title", box, size, f"{more} />")
		return text

	def fitTitle(self, text, box):
		"""
		@param box: see titleBox
		@return: size of the font, list of the pages
		"""
		width, height, size = box
		inPages = config.plugins.dreamplex.displayLongTitles.value == "pages"
		smallest = max(10, size * 6 // 10) if inPages else 8
		while True:
			lines = wrap(text, max(1, int(width / (size * self.CHAR)))) or [""]
			count = max(1, int(height / (size * self.LINE)))
			if len(lines) <= count or size <= smallest:
				break
			size -= 1
		if len(lines) <= count or not inPages:
			return size, ["\n".join(lines[:count])]
		return size, ["\n".join(lines[x:x + count]) for x in range(0, len(lines), count)]

	def buildSkin(self, name, isPlayer):
		width, height = self.getSize()
		if self.isLarge(width, height):
			kind = config.plugins.dreamplex.displayPicture.value
			rows = self.getWide(width, height, isPlayer, kind == "side") if kind in ("large", "side") else self.getBeside(width, height, isPlayer, kind == "beside")
		else:
			rows = self.getSmall(width, height, isPlayer)
		return f'<screen name="{name}" position="0,0" size="{width},{height}" backgroundColor="#00000000" flags="wfNoBorder">{"".join(rows)}</screen>'

	def getScale(self):
		"""@return: for the title, for the lines that need their place"""
		scale = self.FONTS[config.plugins.dreamplex.displayFont.value]
		return scale, 1 + (scale - 1) / 2

	def getBeside(self, width, height, isPlayer, hasPicture):
		scale, lineScale = self.getScale()
		margin = height // 30
		left, rows = margin, []
		if hasPicture:
			percent = 45 if config.plugins.dreamplex.displayArt.value == "art" else 36
			pictureWidth = self.getPictureBox((0, 0, width * percent // 100, height - 2 * margin))[2]
			rows.append(self.getPicture((margin, margin, pictureWidth, height - 2 * margin)))
			left = pictureWidth + 2 * margin
		textWidth = width - left - margin
		line = int(height / 9 * lineScale)
		small = line * 3 // 4
		bottom = height - margin - line
		barTop = bottom - margin - height // 24
		infoTop = (barTop if isPlayer else bottom) - margin - 2 * line
		rows.append(self.getTitle((left, margin, textWidth, infoTop - 2 * margin), int(height / 9 * scale), f'{self.WHITE} valign="top"'))
		rows.append(self.getText("name", "info", (left, infoTop, textWidth, 2 * line), small, f'{self.GREY} valign="center" />'))
		half = textWidth // 2
		if isPlayer:
			rows.append(self.getBar((left, barTop, textWidth, height // 24), displayBar.getAttributes(textWidth, height // 24)))
			rows.append(self.getValue("remaining", (left + half, bottom, textWidth - half, line), small, f'{self.WHITE} halign="right" valign="center"'))
		rows.append(self.getValue("clock", (left, bottom, half, line), small, f'{self.ORANGE} valign="center"'))
		return rows

	def getWide(self, width, height, isPlayer, hasColumn):
		"""A picture as large as it goes, the title below it, times below that or in a column on the right."""
		lineScale = self.getScale()[1]
		margin = height // 40
		full = width - 2 * margin
		line = int(height / 10 * lineScale)
		values = self.getRows(isPlayer) if hasColumn else []
		bottom, rows = height - margin, []
		if not isPlayer or not values:
			bottom -= line
			if isPlayer:
				third = full // 3
				for index, (kind, align, color) in enumerate((("elapsed", "left", self.GREY), ("end", "center", self.ORANGE), ("remaining", "right", self.WHITE))):
					rows.append(self.getValue(kind, (margin + index * third, bottom, third, line), line * 3 // 4, f'{color} halign="{align}" valign="center"'))
			else:
				hasClock = "clock" not in [x[0] for x in values]
				clockWidth = min(full // 3, int(line * 3 / 4 * 5 * self.CHAR) + margin) if hasClock else 0
				rows.append(self.getText("name", "info", (margin, bottom, full - clockWidth - margin, line), line * 3 // 4, f'{self.GREY} valign="center" noWrap="1" />'))
				if hasClock:
					rows.append(self.getValue("clock", (margin + full - clockWidth, bottom, clockWidth, line), line * 3 // 4, f'{self.ORANGE} halign="right" valign="center"'))
		if isPlayer:
			bar = max(4, height // 28)
			bottom -= bar + margin
			rows.append(self.getBar((margin, bottom, full, bar), displayBar.getAttributes(full, bar)))
		titleHeight = int(height / 8 * lineScale)
		bottom -= titleHeight + margin // 2
		rows.append(self.getTitle((margin, bottom, full, titleHeight), int(titleHeight / self.LINE), f'{self.WHITE} halign="center" valign="center"'))
		areaHeight = bottom - 2 * margin
		columnWidth = width * (34 if config.plugins.dreamplex.displayArt.value == "art" else 50) // 100 if values else 0
		pictureWidth = full - columnWidth - (margin if values else 0)
		rows.append(self.getPicture((margin, margin, pictureWidth, areaHeight)))
		return rows + self.getColumn((margin + full - columnWidth, margin, columnWidth, areaHeight), values)

	def getColumn(self, box, values):
		left, top, width, height = box
		align = f'halign="{config.plugins.dreamplex.displayAlign.value}"'
		rows = []
		for index, (kind, percent) in enumerate(values):
			rowHeight = height // len(values) - 1
			place = top + index * (rowHeight + 1)
			if index and config.plugins.dreamplex.displayLines.value:
				rows.append(f'<eLabel position="{left},{place - 1}" size="{width},1" backgroundColor="#00b0b0b0" />')
			if config.plugins.dreamplex.displayLabels.value:
				labelHeight = rowHeight * 3 // 10
				rows.append(f'<eLabel text={quoteattr(self.getLabel(kind))} position="{left},{place}" size="{width},{labelHeight}" font="Regular;{max(1, labelHeight * 4 // 5)}" noWrap="1" {self.GREY} backgroundColor="#00000000" {align} valign="center" />')
				place += labelHeight
				rowHeight -= labelHeight
			letters = {"clock": 5, "date": 6, "end": 5, "percent": 5}.get(kind, 7 if config.plugins.dreamplex.displaySeconds.value else 4)
			size = int(min(rowHeight / self.LINE, width / letters / self.CHAR) * percent / 100)
			rows.append(self.getValue(kind, (left, place, width, rowHeight), size, f'{self.ORANGE if kind == "clock" else self.WHITE} {align} valign="center"'))
		return rows

	def getSmall(self, width, height, isPlayer):
		"""One colour or few: no grey, and as large as it goes."""
		line = max(10, height // 4)
		bar = max(3, height // 16) if isPlayer else 0
		textHeight = height - line - (bar + 2 if bar else 0)
		# two lines of the title where they can be read
		size = max(10, textHeight // (2 if textHeight >= 30 else 1) * 4 // 5)
		rows = [self.getTitle((0, 0, width, textHeight), size, 'halign="center" valign="center"')]
		half = width // 2
		if isPlayer:
			rows.append(self.getBar((0, textHeight + 1, width, bar), 'borderWidth="1"'))
			rows.append(self.getValue("remaining", (half, height - line, width - half, line), line * 4 // 5, 'halign="right" valign="center"'))
		rows.append(self.getValue("clock", (0, height - line, half if isPlayer else width, line), line * 4 // 5, f'halign="{"left" if isPlayer else "center"}" valign="center"'))
		return rows


displayLayout = DisplayLayout()


class DPS_DisplayTitle(ScreenSummary):
	"""
	The title that is selected. For skinners: "poster" (Pixmap), "title" and
	"info" (Label), "titleText" (Source, the title for RunningText); a skin
	has to be made for the display (id="1").
	"""

	IS_PLAYER = False
	PAGE_TIME = 4000  # milliseconds

	def __init__(self, session, parent):
		from .DP_Wall import PictureLoader  # the wall imports this module
		ScreenSummary.__init__(self, session, parent)
		self.updateSkinName()
		self.skin = displayLayout.buildSkin(self.__class__.__name__, self.IS_PLAYER)
		self.titleBox = displayLayout.titleBox
		self["poster"] = Pixmap()
		self["title"] = Label("")
		self["titleText"] = StaticText("")
		self["info"] = Label("")
		self.source = parent
		self.pages = []
		self.pictureBox = None  # where the skin has it
		self.pageTimer = eTimer()
		self.pageTimer.callback.append(self.showNextPage)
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
		self.pageTimer.stop()
		self.pictures.close()
		if self.showTitle in (getattr(self.source, "onDisplay", None) or []):  # the screen may be gone already
			self.source.onDisplay.remove(self.showTitle)

	def showTitle(self, data):
		from .DP_Wall import titleTexts
		self.pictures.clear()
		self["poster"].hide()
		self.showText(titleTexts.getFullName(data) if data else self.source.getTitle())
		self.showInfo(titleTexts.getInfo(data) if data else "")
		instance = self["poster"].instance
		if data and instance is not None:  # the small ones have none
			width, height = self.pictureBox[2:] if self.pictureBox else (instance.size().width(), instance.size().height())
			if width > 0 and height > 0:  # else it is not in this skin
				self.pictures.add("poster", data, config.plugins.dreamplex.displayArt.value, width, height)

	def showInfo(self, text):
		"""Only as many of the details as there is room for, none of them cut or in two lines."""
		parts = [x.replace(" ", "\u00a0") for x in text.split("   ")]
		instance = self["info"].instance
		self["info"].setText("   ".join(parts))
		while instance is not None and len(parts) > 1 and not self.isFitting(instance):
			parts.pop()
			self["info"].setText("   ".join(parts))

	def isFitting(self, label):
		wanted, place = label.calculateSize(), label.size()
		return wanted.width() <= place.width() and wanted.height() <= place.height()

	def showText(self, text):
		self["titleText"].setText(text)
		size, self.pages = displayLayout.fitTitle(text, self.titleBox)
		if self["title"].instance is not None:
			self["title"].instance.setFont(gFont("Regular", size))
		self["title"].setText(self.pages[0])
		if len(self.pages) > 1:
			self.pageTimer.start(self.PAGE_TIME, False)
		else:
			self.pageTimer.stop()

	def showNextPage(self):
		self.pages = self.pages[1:] + self.pages[:1]
		self["title"].setText(self.pages[0])

	def showPicture(self, name, picture):
		# the cover of an album is a square and would be stretched
		instance = self[name].instance
		if self.pictureBox is None:
			self.pictureBox = (instance.position().x(), instance.position().y(), instance.size().width(), instance.size().height())
		x, y, width, height = self.pictureBox
		size = picture.size()
		instance.resize(size)
		instance.move(ePoint(x + (width - size.width()) // 2, y + (height - size.height()) // 2))
		instance.setPixmap(picture)
		self[name].show()


class DPS_DisplayPlayer(DPS_DisplayTitle):
	"""
	The title that is playing. For skinners: as DPS_DisplayTitle, and the
	sources "progress", "elapsed", "remaining", "length", "end", "percent".
	They come from the player of the plugin, the decoder knows no position
	when the server converts the title.
	"""

	IS_PLAYER = True
	TIMES = ("elapsed", "remaining", "length", "end", "percent")

	def __init__(self, session, parent):
		DPS_DisplayTitle.__init__(self, session, parent)
		self["progress"] = Progress()
		for name in self.TIMES:
			self[name] = StaticText("")
		self.clock = eTimer()
		self.clock.callback.append(self.showTimes)

	def start(self):
		DPS_DisplayTitle.start(self)
		self.showTimes()
		self.clock.start(1000, False)

	def stop(self):
		self.clock.stop()
		DPS_DisplayTitle.stop(self)

	def getTimes(self, position, length, now):
		"""@return: percent, texts in the order of TIMES"""
		if position is None or length <= 0:
			return 0, ("",) * len(self.TIMES)
		position = min(max(position, 0), length)
		percent = position * 100 // length
		return percent, (self.formatTime(position), f"-{self.formatTime(length - position)}", self.formatTime(length), f"{now + timedelta(seconds=length - position):%H:%M}", f"{percent} %")

	def formatTime(self, seconds):
		if config.plugins.dreamplex.displaySeconds.value:
			text = f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02d}"
		else:
			text = f"{seconds // 3600}:{seconds // 60 % 60:02d}"
		return text

	def showTimes(self):
		if not isScreenClosed(self.source):
			percent, texts = self.getTimes(self.source.getPlaybackPosition(), self.source.getMediaDuration(), datetime.now())
			percent = max(1, percent)  # enigma2 draws the whole picture of a bar that is empty
			if percent != self["progress"].value:
				self["progress"].value = percent
			for name, text in zip(self.TIMES, texts):
				if text != self[name].text:  # drawn only if there is something new
					self[name].setText(text)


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
