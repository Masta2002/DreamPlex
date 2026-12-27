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
from xml.etree.ElementTree import SubElement

from enigma import eListboxPythonMultiContent, eSize, eTimer, getDesktop, gFont, RT_HALIGN_LEFT, RT_VALIGN_CENTER

from skin import parseColor
from Components.ActionMap import HelpableActionMap
from Components.config import config, NumericalTextInput
from Components.Label import Label, MultiColorLabel
from Components.MenuList import MenuList
from Components.VideoWindow import VideoWindow
from Screens.HelpMenu import HelpableScreen
from Screens.Screen import Screen

from . import _
from .DP_ViewFactory import translateValues
from .DPH_Common import addNewScreen, closePlugin, getSkinHighlightedColor, getSkinNormalColor, getXmlContent, printl2 as printl, writeXmlContent
from .DPH_Singleton import Singleton


class DPH_ScreenHelper:
	width = "195"
	height = "268"
	miniTv = False  # also for a skin whose params do not know the screen

	# rotating "busy" spinner (see startBusy/stopBusy). Skins ship a
	# MultiPixmap named "busy" with this many frames; keep the two in sync.
	BUSY_FRAMES = 12
	BUSY_INTERVAL_MS = 90
	busyTimer = None
	busyFrame = 0

	def __init__(self, forceMiniTv=False):
		self.stopLiveTvOnStartup = config.plugins.dreamplex.stopLiveTvOnStartup.value

		# we use this e.g in DP_View to use miniTv for backdrops via libiframe
		self.forceMiniTv = forceMiniTv

		if not self.stopLiveTvOnStartup or self.forceMiniTv:
			self["miniTv"] = VideoWindow(decoder=0)
			self.miniTvInUse = True
		else:
			self["miniTv"] = Label()

	def initMiniTv(self, width=None, height=None):
		"""
		the width and height is in params files a param section on its own
		but for the views the settings located there for this reason
		we have both ways.
		"""

		if not self.stopLiveTvOnStartup or self.forceMiniTv:
			if width is None or height is None:
				width, height = self.getMiniTvParams()
			instance = self["miniTv"].instance
			if instance is not None:  # a skin may do without
				instance.setFBSize(getDesktop(0).size())
				instance.resize(eSize(int(width), int(height)))
		else:
			self["miniTv"].hide()

	def getMiniTvParams(self):
		width = 400
		height = 225
		printl(f"screenName: {self.screenName}", self, "D")

		if self.height is not None and self.width is not None:
			height = self.height
			width = self.width

		printl(f"width: {width} - height: {height}", self, "D")
		return int(width), int(height)

	def initScreen(self, screenName):
		tree = Singleton().getSkinParamsInstance()

		self.screenName = screenName

		for screen in tree.findall('screen'):
			name = str(screen.get('name'))

			if name == self.screenName:
				self.miniTv = translateValues(str(screen.get('miniTv')))
				if self.miniTv:
					self.width = screen.get('width')
					self.height = screen.get('height')
				else:
					self.Poster = translateValues(str(screen.get('usePoster')))
					if self.Poster:
						self.width = screen.get('width')
						self.height = screen.get('height')

	# busy spinner - a rotating MultiPixmap shown while a background request is
	# in flight. Now that the network I/O runs off the main loop the GUI stays
	# alive, so the user needs a hint that something is loading. Degrades to a
	# no-op when the active skin does not ship the "busy" widget (external
	# skins), so a text hint on the existing labels stays the universal
	# fallback.
	def getBusyWidget(self, name="busy"):
		"""@param name: "busyText" is the caption, the screen sets its text"""
		widget = self[name] if name in self else None
		return widget if getattr(widget, "instance", None) is not None else None

	def startBusy(self):
		widget = self.getBusyWidget()
		if widget is None:
			printl("no busy widget in this skin", self, "D")
			return

		if self.busyTimer is None:
			self.busyTimer = eTimer()
			self.busyTimer.callback.append(self.showNextBusyFrame)

		self.busyFrame = 0
		widget.setPixmapNum(0)
		widget.show()
		caption = self.getBusyWidget("busyText")
		if caption is not None:
			caption.show()

		self.busyTimer.start(self.BUSY_INTERVAL_MS)

	def showNextBusyFrame(self):
		widget = self.getBusyWidget()
		if widget is not None:
			self.busyFrame = (self.busyFrame + 1) % self.BUSY_FRAMES
			widget.setPixmapNum(self.busyFrame)

	def stopBusy(self):
		if self.busyTimer is not None:
			self.busyTimer.stop()
		for name in ("busy", "busyText"):
			widget = self.getBusyWidget(name)
			if widget is not None:
				widget.hide()


class DPH_PlexScreen:
	def setColorFunctionIcons(self):
		for color in ("red", "green", "yellow", "blue"):
			try:
				self[f"btn_{color}"].instance.setPixmapFromFile(self.guiElements[f"key_{color}"])
			except (AttributeError, KeyError):  # not on this screen or not in this skin
				pass


class DPH_SettingsGroups:
	"""
	Settings in groups: the first page lists the groups, OK opens one, EXIT
	goes back, "<" and ">" go to the group before and after it.

	For a ConfigListScreen. createSetup() fills self.cfglist with all rows as
	one long list, each group below a heading, which is a row with the item
	config.plugins.dreamplex.about. showSettings() then shows what is open.
	"""

	group = None  # the text of the heading, None is the list of the groups

	def getGroups(self):
		groups = []
		for row in self.cfglist:
			if row[1] is config.plugins.dreamplex.about:
				groups.append((row, []))
			else:
				# ">" and ">>" were there for the long list
				name = row[0].strip()
				groups[-1][1].append((("    " if name.startswith(">>") else "") + name.lstrip("> "), *row[1:]))
		return groups

	def showSettings(self):
		groups = self.getGroups()
		rows = next((x[1] for x in groups if x[0][0] == self.group), None)
		if rows is None:
			self.group = None
			rows = [x[0] for x in groups]
		self["config"].list = rows
		self["config"].l.setList(rows)
		title = self.settingsTitle
		if self.group is not None:
			# the keys "<" and ">" lead to the others
			place = [x[0][0] for x in groups].index(self.group) + 1
			title = f"{self.group}   < {place}/{len(groups)} >"
		self.setTitle(title)

	def showGroup(self, group, index=0):
		self.group = group
		self.createSetup()
		self["config"].setCurrentIndex(index)

	def openGroup(self):
		"""OK on a heading. False on any other row."""
		current = self["config"].getCurrent()
		isHeading = bool(current) and current[1] is config.plugins.dreamplex.about
		if isHeading:
			self.showGroup(current[0])
		return isHeading

	def closeGroup(self):
		"""EXIT in a group. False if none is open."""
		isOpen = self.group is not None
		if isOpen:
			names = [x[0][0] for x in self.getGroups()]
			self.showGroup(None, names.index(self.group) if self.group in names else 0)
		return isOpen

	def moveGroup(self, step):
		if self.group is not None:
			names = [x[0][0] for x in self.getGroups()]
			self.showGroup(names[(names.index(self.group) + step) % len(names)])

	# in the list of the groups there is nothing to change. What follows a
	# change is up to the on_change of the screen
	def keyLeft(self):
		if self.group is not None:
			super().keyLeft()

	def keyRight(self):
		if self.group is not None:
			super().keyRight()

	def updateHelp(self):
		current = self["config"].getCurrent()
		self["help"].setText(current[2] if current else "")

	def previousGroup(self):
		self.moveGroup(-1)

	def nextGroup(self):
		self.moveGroup(1)


class DPH_MultiColorFunctions:
	def __init__(self):
		self.colorFunctionContainer = {"red": {}, "green": {}, "yellow": {}, "blue": {}}

	def setColorFunction(self, color, level, functionList):
		self.colorFunctionContainer[color][level] = functionList

	def getColorFunction(self, color, level):
		functionList = self.colorFunctionContainer[color].get(level)
		return functionList[1] if functionList else False

	def alterColorFunctionNames(self, level):
		for color, functions in self.colorFunctionContainer.items():
			functionList = functions[level]

			if functionList is not None:
				# if it is not already visible we change this now
				if self[f"btn_{color}Text"].getVisible() == 0:
					self[f"btn_{color}Text"].show()
					self[f"btn_{color}"].show()

				self[f"btn_{color}Text"].setText(functionList[0])
			elif self[f"btn_{color}Text"].getVisible() == 1:
				self[f"btn_{color}Text"].hide()
				self[f"btn_{color}"].hide()

	def setMultiLevelElements(self, levels):
		self.levels = levels

		dp_highlighted = parseColor(getSkinHighlightedColor())
		dp_normal = parseColor(getSkinNormalColor())

		for i in range(1, int(levels) + 1):
			self[f"L{i}"] = MultiColorLabel()
			self[f"L{i}"].foreColors = [dp_highlighted, dp_normal]
			self[f"L{i}"].setText(str(i))

	def setLevelActive(self, currentLevel):
		self.currentFunctionLevel = currentLevel
		printl(f"currentFunctionLevel: {self.currentFunctionLevel}", self, "D")

		for i in range(1, int(self.levels) + 1):
			if int(self.currentFunctionLevel) == int(i):
				self[f"L{i}"].setForegroundColorNum(0)
			else:
				self[f"L{i}"].setForegroundColorNum(1)


class DPH_Screen(Screen, HelpableScreen):

	ALLOW_SUSPEND = True  # OpenViX: else the power key does nothing in here

	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)

		self["globalActions"] = HelpableActionMap(self, "DP_PluginCloser",
			{
				"stop": (self.closePlugin, _("Close DreamPlex")),
			}, -2)

		self.onLayoutFinish.append(self.addNewScreen)

	def addNewScreen(self):
		addNewScreen(self)

	def closePlugin(self):
		closePlugin(self.session)


class DPH_Filter(NumericalTextInput):
	def __init__(self):
		NumericalTextInput.__init__(self)

		self["number_key_popup"] = Label()
		self["number_key_popup"].hide()

		self["filterActions"] = HelpableActionMap(self, "DP_FilterMenuActions",
			{
			"1": (self.onKey1, None),
			"2": (self.onKey2, None),
			"3": (self.onKey3, None),
			"4": (self.onKey4, None),
			"5": (self.onKey5, None),
			"6": (self.onKey6, None),
			"7": (self.onKey7, None),
			"8": (self.onKey8, None),
			"9": (self.onKey9, None),
			"0": (self.onKey0, None),
			}, -2)

		# for number key input
		self.setUseableChars(' 1234567890abcdefghijklmnopqrstuvwxyz')

	def onKey1(self):
		self.onNumberKey(1)

	def onKey2(self):
		self.onNumberKey(2)

	def onKey3(self):
		self.onNumberKey(3)

	def onKey4(self):
		self.onNumberKey(4)

	def onKey5(self):
		self.onNumberKey(5)

	def onKey6(self):
		self.onNumberKey(6)

	def onKey7(self):
		self.onNumberKey(7)

	def onKey8(self):
		self.onNumberKey(8)

	def onKey9(self):
		self.onNumberKey(9)

	def onKey0(self):
		self.onNumberKey(0)

	def onNumberKey(self, number):
		printl(str(number), self, "I")

		key = self.getKey(number)
		if key is not None:
			keyvalue = key
			if len(keyvalue) == 1:
				self.onNumberKeyLastChar = keyvalue[0].upper()
				self.onNumberKeyPopup(self.onNumberKeyLastChar, True)

	def onNumberKeyPopup(self, value, visible):
		if visible:
			self["number_key_popup"].setText(value)
			self["number_key_popup"].show()
		else:
			self["number_key_popup"].hide()

	def timeout(self):
		"""
		onNumberKeyTimeout
		"""

		printl(self.onNumberKeyLastChar, self, "I")
		self.filter()

		self.onNumberKeyPopup(self.onNumberKeyLastChar, False)
		NumericalTextInput.timeout(self)


class DPH_LetterJump(NumericalTextInput):
	"""
	The number keys go to the next entry of "menu" with that letter, twice the
	same key means its second letter. For skinners: "number_key_popup" (Label).
	"""

	def __init__(self):
		NumericalTextInput.__init__(self)
		self["number_key_popup"] = Label()
		self["number_key_popup"].hide()
		actions = {str(x): (lambda digit=x: self.jumpToLetter(digit), None) for x in range(10)}
		actions["2"] = (actions["2"][0], _("Keys 0 to 9: next entry with this letter"))
		self["letterActions"] = HelpableActionMap(self, "DP_FilterMenuActions", actions, -2)
		self.setUseableChars("1234567890abcdefghijklmnopqrstuvwxyz")

	def jumpToLetter(self, digit):
		letter = self.getKey(digit)
		if letter:
			self["number_key_popup"].setText(letter.upper())
			self["number_key_popup"].show()
			rows = self["menu"].list or []
			index = self["menu"].getIndex() or 0
			for step in range(1, len(rows) + 1):
				target = (index + step) % len(rows)
				if str(rows[target][0]).upper().startswith(letter.upper()):
					self["menu"].setIndex(target)
					self.refreshMenu()
					break

	def timeout(self):
		self["number_key_popup"].hide()
		NumericalTextInput.timeout(self)


class DPH_RowList(MenuList):
	"""A list with columns, in the size of the screen. A row begins with the
	element it shows; a column is its left edge, its width and its text."""

	ROW_HEIGHT = 26

	def __init__(self, menuList, enableWrapAround=True):
		MenuList.__init__(self, menuList, enableWrapAround, eListboxPythonMultiContent)
		self.scale = getDesktop(0).size().width() / 1280
		self.l.setFont(0, gFont("Regular", int(20 * self.scale)))
		self.l.setItemHeight(int(self.ROW_HEIGHT * self.scale))

	def getRow(self, element, *columns):
		row = [element]
		for left, width, text in columns:
			row.append((eListboxPythonMultiContent.TYPE_TEXT, int(left * self.scale), 0, int(width * self.scale), int(self.ROW_HEIGHT * self.scale), 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(text)))
		return row


class DPH_StoredRows(DPH_RowList):
	"""Rows that belong to one server, from a file in the folder of the settings: <server id="0"><user .../></server>"""

	FILE = ROW = ""  # name of the file, name of the elements

	def __init__(self, menuList, serverID, tree, enableWrapAround=True):
		self.serverID = serverID
		self.tree = tree
		DPH_RowList.__init__(self, menuList, enableWrapAround)
		self.location = self.getLocation()

	@classmethod
	def getLocation(cls):
		return join(config.plugins.dreamplex.configfolderpath.value, cls.FILE)

	def getColumns(self, element):
		"""@return: see getRow()"""
		raise NotImplementedError

	def buildList(self):
		server = self.getServer(self.tree)
		self.list = [self.getRow(x, *self.getColumns(x)) for x in (server.findall(self.ROW) if server is not None else ())]
		self.l.setList(self.list)
		self.moveToIndex(0)

	def reload(self):
		tree = getXmlContent(self.location)
		if tree is not None:  # else the list stays as it is
			self.tree = tree
			self.buildList()

	def getServer(self, tree):
		return next((x for x in tree.findall("server") if str(x.get("id")) == str(self.serverID)), None)

	def change(self, rowId, values=None):
		"""
		Raises OSError if the file cannot be read or written.

		@param rowId: the row to delete or to replace. None: a new one with the next number
		@param values: dict of a new row
		"""
		tree = getXmlContent(self.location)
		if tree is None:
			raise OSError(_("This file cannot be read:\n%s") % self.location)

		server = self.getServer(tree)
		if server is None:
			server = SubElement(tree, "server", {"id": str(self.serverID)})
		rows = server.findall(self.ROW)
		for row in rows:
			if row.get("id") == str(rowId):
				server.remove(row)
		if values is not None:
			if rowId is None:
				rowId = max((int(x.get("id")) for x in rows), default=0) + 1
			SubElement(server, self.ROW, {"id": str(rowId), **values})
		writeXmlContent(tree, self.location)
