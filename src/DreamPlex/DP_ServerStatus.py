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

from socket import create_connection
from time import monotonic

from enigma import eTimer

from Components.config import config
from Components.SystemInfo import BoxInfo

from . import _
from .DP_SystemInfo import systemInfo
from .DPH_Common import isScreenClosed, printl2 as printl, runInThread


class ServerStatus:
	"""
	Whether the servers answer and let us in, for the point beside their name.

	The answers stay when a screen is closed, the next one starts with them.
	"""

	CHECKING, ONLINE, REFUSED, OFFLINE = range(4)
	COLORS = {CHECKING: "009e9e9e", ONLINE: "0000c853", REFUSED: "00ffc107", OFFLINE: "00e53935"}
	POINT = "\u25cf"
	TIMEOUT = 4
	STAYS = 300  # seconds, then it is asked again whether the server lets us in

	def __init__(self):
		self.answers = {}  # server: its state and when it was asked the last time
		self.asked = set()  # the servers whose answer is on its way
		self.screens = []  # what is seen now

	def isShown(self, entry):
		return config.plugins.dreamplex.serverStatus.value and entry.state.value

	def getKey(self, server):
		"""With other settings it is another server."""
		return server["host"], server["url"], server["token"], server["user"]

	def getState(self, server):
		return self.answers.get(self.getKey(server), (self.CHECKING, 0))[0]

	def getName(self, entry, name):
		"""@return: the name with the point"""
		if not self.isShown(entry):
			return name
		point = f"\\c{self.COLORS[self.getState(systemInfo.getServer(entry))]}{self.POINT}"
		# openATV 7 cannot go back to the colour of the text, so there the point is the last thing
		version = str(BoxInfo.getItem("imageversion") or "")
		isOld = BoxInfo.getItem("distro") == "openatv" and version.partition(".")[0].isdigit() and int(version.partition(".")[0]) < 8
		return f"{name} {point}" if isOld else f"{point}\\C {name}"

	def getText(self, entry, canWake=False):
		"""@param canWake: whether OK offers to start a server that is off"""
		if not self.isShown(entry):
			return ""
		server = systemInfo.getServer(entry)
		state = self.getState(server)
		if state == self.CHECKING:
			text = _("Is being checked ...")
		elif state == self.REFUSED:
			text = _("Online, please sign in.")
		elif state == self.ONLINE:
			text = _("Online, signed in as %s.") % server["user"] if server["user"] else _("Online.")
		elif server["host"] is None:
			text = _("plex.tv is not reachable. Check the internet connection.")
		elif canWake and entry.wol.value and entry.connectionType.value == "0":
			text = _("Offline. OK can start the server with Wake on LAN.")
		else:
			text = _("Offline.")
		return text

	def getNewState(self, server, isKnown):
		"""
		In a thread.

		@param isKnown: it let us in a short time ago, so it is enough that it answers. More would keep the disks of a NAS awake
		"""
		if server["host"] is None:
			isReachable, isSignedIn = systemInfo.askPlexTv(server["token"])[:2]
		else:
			try:
				create_connection((server["host"], server["port"]), timeout=self.TIMEOUT).close()
				isReachable = isSignedIn = True
			except (OSError, OverflowError, ValueError):
				isReachable = isSignedIn = False
			if isReachable and not isKnown:
				version, isSignedIn = systemInfo.askServer(server)[:2]
				isReachable = bool(version)
		return self.ONLINE if isSignedIn else self.REFUSED if isReachable else self.OFFLINE

	def check(self):
		for entry in config.plugins.dreamplex.Entries:
			if self.isShown(entry):
				server = systemInfo.getServer(entry)
				key = self.getKey(server)
				if key not in self.asked:
					self.asked.add(key)
					state, begin = self.answers.get(key, (self.CHECKING, 0))
					isKnown = state == self.ONLINE and monotonic() - begin < self.STAYS
					runInThread(lambda server=server, isKnown=isKnown: self.getNewState(server, isKnown), lambda state, error, key=key, isKnown=isKnown: self.onState(key, state, isKnown), screen=None)  # the answer is kept for the next screen

	def onState(self, key, state, isKnown):
		self.asked.discard(key)
		before, begin = self.answers.get(key, (self.CHECKING, 0))
		if state is None:  # something went wrong with the question
			state = self.OFFLINE
		self.answers[key] = state, begin if isKnown and state == self.ONLINE else monotonic()
		if state != before:
			printl(f"{key[0] or 'plex.tv'}: {('checking', 'online', 'sign-in refused', 'offline')[state]}", self, "I")
			for screen in list(self.screens):
				if isScreenClosed(screen):
					self.screens.remove(screen)
				else:
					screen.onServerStatus()


serverStatus = ServerStatus()


class ShowsServerStatus:
	"""For a screen with the names of servers. It has onServerStatus(), which shows them again."""

	EVERY = 60 * 1000

	statusTimer = None

	def initServerStatus(self):
		self.statusTimer = eTimer()
		self.statusTimer.callback.append(serverStatus.check)
		self.onShow.append(self.startServerStatus)
		self.onHide.append(self.stopServerStatus)
		self.onClose.append(self.stopServerStatus)

	def startServerStatus(self):
		if self not in serverStatus.screens:
			serverStatus.screens.append(self)
		self.statusTimer.start(self.EVERY, False)
		serverStatus.check()

	def stopServerStatus(self):
		self.statusTimer.stop()
		if self in serverStatus.screens:
			serverStatus.screens.remove(self)
