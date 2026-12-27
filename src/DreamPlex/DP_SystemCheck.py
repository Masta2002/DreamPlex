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
from Components.ActionMap import ActionMap
from Components.config import config
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Screens.Console import Console
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Standby import QUIT_RESTART, TryQuitMainloop

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_SystemInfo import systemInfo
from .DP_ViewFactory import getGuiElements
from .DPH_Common import isServiceAppInstalled, runInThread
from .DPH_ScreenHelper import DPH_PlexScreen


class DPS_SystemCheck(ShowsKeys, Screen, DPH_PlexScreen):
	"""
	Looks for what keeps DreamPlex from working. OK on a row says what to do
	and installs a missing package, green installs all of them.
	"""

	SERVICE_APP = "enigma2-plugin-systemplugins-serviceapp"

	def __init__(self, session):
		Screen.__init__(self, session)
		self.initKeys()
		self.guiElements = getGuiElements()

		self["actions"] = ActionMap(["ColorActions", "SetupActions"],
		{
			"ok": self.showHint,
			"cancel": self.close,
			"red": self.close,
			"green": self.installAll,
		}, -1)

		self["header"] = Label()
		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label(_("Install"))
		self["content"] = MenuList([])
		self.packages = []  # all that are missing
		self.wanted = []  # those that are installed now

		self.onLayoutFinish.append(self.finishLayout)

	def finishLayout(self):
		self.setTitle(_("System - System check"))
		self.setColorFunctionIcons()
		self.startChecks()

	def startChecks(self):
		self["header"].setText(_("Loading..."))
		self.packages = []
		self.showGreen()
		servers, folders = systemInfo.getServers(), systemInfo.getFolders()
		player = config.plugins.dreamplex.playerService.value
		runInThread(lambda: systemInfo.getChecks(servers, folders, player), self.onChecks, screen=self)

	def onChecks(self, checks, error):
		if error:
			self["header"].setText(_("Error: ") + str(error))
		else:
			problems = [x for x in checks if not x[1]]
			self.packages = list(dict.fromkeys(x[3] for x in problems if x[3]))
			if self.packages:
				text = _("Problems: %d. OK shows what to do, green installs what is missing.") % len(problems)
			elif problems:
				text = _("Problems: %d. OK shows what to do.") % len(problems)
			else:
				text = _("Everything is fine.")
			self["header"].setText(text)
			self.showGreen()
			rows = problems + [x for x in checks if x[1]]
			self["content"].setList([(f"{_('OK') if isFine else _('Problem')}  -  {name}", isFine, hint, package) for name, isFine, hint, package in rows])

	def showGreen(self):
		for name in ("btn_green", "btn_greenText"):
			if self.packages:
				self[name].show()
			else:
				self[name].hide()

	def showHint(self):
		current = self["content"].getCurrent()
		if current:
			text, isFine, hint, package = current
			if not isFine and package:
				self.askToInstall([package], hint)
			else:
				self.session.open(MessageBox, _("Nothing to do here.") if isFine else hint, MessageBox.TYPE_INFO if isFine else MessageBox.TYPE_WARNING)

	def installAll(self):
		if self.packages:
			self.askToInstall(self.packages, "\n".join(self.packages))

	def askToInstall(self, packages, text):
		self.wanted = packages
		self.session.openWithCallback(self.install, MessageBox, f"{text}\n\n{_('Install it from the feed now?')}", MessageBox.TYPE_YESNO)

	def install(self, isWanted):
		if isWanted:
			# text and no tuples: the console of OpenViX takes nothing else
			self.session.openWithCallback(self.onInstalled, Console, _("Install from the feed"), ["opkg update", f"opkg install {' '.join(self.wanted)}"])

	def onInstalled(self, *args):
		self.startChecks()
		if self.SERVICE_APP in self.wanted and isServiceAppInstalled():
			self.session.openWithCallback(self.restart, MessageBox, _("ServiceApp is only used after a restart of the GUI. Restart it now?"), MessageBox.TYPE_YESNO)

	def restart(self, isWanted):
		if isWanted:
			self.session.open(TryQuitMainloop, QUIT_RESTART)
