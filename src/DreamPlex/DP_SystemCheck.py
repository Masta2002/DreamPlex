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
from Components.MenuList import MenuList
from Components.Label import Label
from Components.config import config

from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from .__common__ import runInThread
from .DP_SystemInfo import systemInfo
from . import _  # _ is translation


class DPS_SystemCheck(Screen):
	"""Looks for what keeps DreamPlex from working. OK on a row says what to do."""

	def __init__(self, session):
		Screen.__init__(self, session)

		self["actions"] = ActionMap(["ColorActions", "SetupActions"],
		{
			"ok": self.showHint,
			"cancel": self.close,
			"red": self.close,
		}, -1)

		self["header"] = Label()
		self["content"] = MenuList([])

		self.onLayoutFinish.append(self.finishLayout)

	def finishLayout(self):
		self.setTitle(_("System - System check"))
		self["header"].setText(_("Loading..."))
		servers, folders = systemInfo.getServers(), systemInfo.getFolders()
		player, videos = config.plugins.dreamplex.playerService.value, config.plugins.dreamplex.useBackdropVideos.value
		runInThread(lambda: systemInfo.getChecks(servers, folders, player, videos), self.onChecks, screen=self)

	def onChecks(self, checks, error):
		if error:
			self["header"].setText(_("Error: ") + str(error))
		else:
			problems = [x for x in checks if not x[1]]
			self["header"].setText(_("Problems: %d. OK shows what to do.") % len(problems) if problems else _("Everything is fine."))
			rows = problems + [x for x in checks if x[1]]
			self["content"].setList([(f"{_('OK') if isFine else _('Problem')}  -  {name}", isFine, hint) for name, isFine, hint in rows])

	def showHint(self):
		current = self["content"].getCurrent()
		if current:
			text, isFine, hint = current
			self.session.open(MessageBox, _("Nothing to do here.") if isFine else hint, MessageBox.TYPE_INFO if isFine else MessageBox.TYPE_WARNING)
