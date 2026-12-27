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
from re import search

from Components.ActionMap import ActionMap
from Components.config import config, configfile
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Screens.Screen import Screen

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_SkinLook import skinLook


class LibraryOrder:
	"""
	Which entries the menu of a server shows and in which order. It is kept
	with the server as names one after the other, "-" in front says hidden.
	Entries that are not in it, a new library for example, come last.
	"""

	def isWanted(self):
		return config.plugins.dreamplex.arrangeLibraries.value

	def isLibrary(self, row):
		return len(row) > 3 and isinstance(row[3], dict) and bool(row[3].get("isSectionRoot"))

	def getName(self, row):
		"""@return: what stays the same for a row, whatever the language and the address, "" for others"""
		data = row[3] if len(row) > 3 and isinstance(row[3], dict) else {}
		if self.isLibrary(row):
			name = data.get("uuid") or data.get("key") or ""
		else:
			name = data.get("special") or data.get("contentUrl", "").split("?")[0].rsplit("/", 1)[-1]
		return str(name).replace(",", "")

	def read(self, serverConfig):
		"""@return: list of (name, whether it is hidden)"""
		return list({x.removeprefix("-"): x.startswith("-") for x in serverConfig.libraryOrder.value.split(",") if x}.items())

	def sort(self, serverConfig, rows):
		"""@return: list of (row, whether it is hidden), all of them"""
		saved = self.read(serverConfig)
		places, hidden = {name: place for place, (name, isHidden) in enumerate(saved)}, {name for name, isHidden in saved if isHidden}
		return [(x, self.getName(x) in hidden) for x in sorted(rows, key=lambda row: places.get(self.getName(row), len(places)))]

	def arrange(self, serverConfig, rows):
		"""@return: the rows to show"""
		if self.isWanted() and any(self.isLibrary(x) for x in rows):
			rows = [row for row, isHidden in self.sort(serverConfig, rows) if not isHidden] or rows
		return rows

	def getHiddenSections(self, serverConfig, rows):
		"""@return: the numbers of the hidden libraries on the server"""
		sections = [search(r"/sections/(\d+)", str(row[3].get("path"))) for row, isHidden in self.sort(serverConfig, rows) if isHidden and self.isLibrary(row)] if self.isWanted() else []
		return {x[1] for x in sections if x}

	def write(self, serverConfig, rows):
		"""@param rows: list of (row, whether it is hidden). What is not among them, as in the menu of films only, keeps its place."""
		new = [(self.getName(row), isHidden) for row, isHidden in rows if self.getName(row)]
		names, waiting = {name for name, isHidden in new}, list(new)
		merged = [waiting.pop(0) if x[0] in names else x for x in self.read(serverConfig)] + waiting
		serverConfig.libraryOrder.value = ",".join(f"{'-' if isHidden else ''}{name}" for name, isHidden in merged)
		serverConfig.libraryOrder.save()
		configfile.save()


libraryOrder = LibraryOrder()


class DPS_LibraryOrder(ShowsKeys, Screen):
	"""
	Hides the entries of the menu of a server and moves them. Closes with True
	if it was saved.

	For skinners: "menu" (MenuList) and the sources "key_red", "key_green",
	"key_yellow" and "key_blue".
	"""

	def __init__(self, session, serverConfig, rows):
		self.skin = self.buildSkin()
		Screen.__init__(self, session)
		self.initKeys()
		self.serverConfig = serverConfig
		self.rows = libraryOrder.sort(serverConfig, [x for x in rows if libraryOrder.getName(x)])
		self["menu"] = MenuList([])
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(_("Move up"))
		self["key_blue"] = StaticText(_("Move down"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.toggle,
			"cancel": self.close,
			"red": self.close,
			"green": self.save,
			"yellow": self.moveUp,
			"blue": self.moveDown
		}, -1)
		self.setTitle(_("Order of the menu - OK shows or hides"))
		self.onLayoutFinish.append(self.showRows)

	def buildSkin(self):
		skinLook.read()
		return skinLook.build("DPS_LibraryOrder", f"""<widget name="menu" position="30,70" size="1220,595" font="{skinLook.font};24" itemHeight="35" foregroundColor="{skinLook.grey}" backgroundColor="{skinLook.background}" transparent="1" foregroundColorSelected="#00ffffff" backgroundColorSelected="{skinLook.selected}" scrollbarMode="showOnDemand" />""", skinLook.KEYS)

	def showRows(self):
		self["menu"].setList([f"{'-' if isHidden else '+'}   {' '.join(str(row[0]).split())}{'   (' + _('hidden') + ')' if isHidden else ''}" for row, isHidden in self.rows])

	def toggle(self):
		index = self["menu"].getSelectedIndex()
		if index < len(self.rows):
			row, isHidden = self.rows[index]
			self.rows[index] = (row, not isHidden)
			self.showRows()

	def moveUp(self):
		self.move(-1)

	def moveDown(self):
		self.move(1)

	def move(self, step):
		index = self["menu"].getSelectedIndex()
		target = index + step
		if index < len(self.rows) and 0 <= target < len(self.rows):
			self.rows[index], self.rows[target] = self.rows[target], self.rows[index]
			self.showRows()
			self["menu"].moveToIndex(target)

	def save(self):
		libraryOrder.write(self.serverConfig, self.rows)
		self.close(True)
