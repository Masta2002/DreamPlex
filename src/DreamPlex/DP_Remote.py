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
from enigma import eTimer

from Screens import Standby  # the module: inStandby changes while the box runs
from Screens.MessageBox import MessageBox
from Tools import Notifications

from .DPH_Common import printl2 as printl
from .DPH_RemoteListener import HttpDaemon
from .DPH_Singleton import Singleton
from .DPH_SubscriptionManager import SubscriptionManager

PTS = 90000
STEP_FORWARD, STEP_BACK = 30, 15  # seconds, as in the app
NETWORK_PAUSE, NETWORK_TRIES = 10000, 30  # ms, the receiver may be faster than its network
SCREEN_PAUSE, SCREEN_TRIES = 200, 50  # ms, a screen needs some time to close


class GlobalVars:
	def __init__(self):
		self.lastKey = None
		self.liveTv = None  # what was on before the app sent a title
		self.library = None  # what the screens used before
		self.nextTitle = None  # waits for the player to close
		self.session = None
		self.daemon = None
		self.notifyWatcher = None
		self.networkTimer = None
		self.networkTries = 0
		self.screenTimer = None
		self.screenTries = 0


globalvars = GlobalVars()


def startRemoteDaemon(session):
	globalvars.session = session
	globalvars.daemon = HttpDaemon(session)
	globalvars.daemon.pump.recv_msg.get().append(gotThreadMsg)
	globalvars.networkTries = NETWORK_TRIES
	tryToStart()


def tryToStart():
	if not globalvars.daemon.start() and globalvars.networkTries > 0:
		globalvars.networkTries -= 1
		if globalvars.networkTimer is None:
			globalvars.networkTimer = eTimer()
			globalvars.networkTimer.callback.append(tryToStart)
		globalvars.networkTimer.start(NETWORK_PAUSE, True)


def stopRemoteDaemon():
	if globalvars.daemon is not None:
		globalvars.daemon.stop()


def isRemoteRunning():
	# it starts with enigma2: turned on in the settings a moment ago there is none
	return globalvars.daemon is not None and globalvars.daemon.isRunning


def getPlayerScreen():
	"""@return: the player, a menu may lie over it. Not asked with its class: that would load the player when enigma2 starts"""
	return SubscriptionManager.findPlayer(globalvars.session)


def gotThreadMsg(msg):
	"""The pump hands a message over, it is not used: the command waits in the queue."""
	data = globalvars.daemon.commands.pop()
	printl(f"remote command: {data}", "DP_Remote::gotThreadMsg", "D")

	command = data.get("command")
	player = getPlayerScreen()
	if player is not None and player.isOver:
		player = None  # it only waits until it can close

	if command in ("playMedia", "showError") and Standby.inStandby is not None:
		# only what somebody wants to see. The app asks for the state every second
		Standby.inStandby.Power()

	if command == "playMedia":
		if player is not None and data["currentKey"] == globalvars.lastKey == (player.getPlayerState() or {}).get("lastKey"):
			printl("this title is playing already", "DP_Remote::gotThreadMsg", "D")
		else:
			startPlayback(data, player)
		globalvars.lastKey = data["currentKey"]

	elif command == "showError":
		Notifications.AddNotification(MessageBox, data["message"], type=MessageBox.TYPE_INFO, timeout=10)

	elif command == "addSubscriber":
		globalvars.daemon.subMgr.addSubscriber(data["protocol"], data["host"], data["port"], data["uuid"], data["commandID"])
		startNotifier()

	elif command == "removeSubscriber":
		globalvars.daemon.subMgr.removeSubscriber(data["uuid"])
		updateNotifier()

	elif command == "updateCommandId":
		globalvars.daemon.subMgr.updateCommandID(data["uuid"], data["commandID"])

	elif command == "stop":
		globalvars.lastKey = None
		if player is not None:
			player.leavePlayerConfirmed(True)

	elif player is not None:
		controlPlayer(player, command, data)


def controlPlayer(player, command, data):
	if command == "pause":
		player.pauseService()

	elif command == "play":
		player.unPauseService()

	elif command == "skipNext":
		if player.nextPlaylistEntryAvailable():
			player.playNextEntry()

	elif command == "skipPrevious":
		if player.currentIndex > 0:
			player.playPreviousEntry()

	elif command == "stepForward":
		player.doSeekRelative(STEP_FORWARD * PTS)

	elif command == "stepBack":
		player.doSeekRelative(-STEP_BACK * PTS)

	elif command == "seekTo":
		player.doSeek(int(float(data["offset"])) * PTS // 1000)  # the app counts in milliseconds

	elif command == "skipTo":
		player.playTitleOfQueue(data["key"], data["itemId"])

	elif command == "setStreams":
		player.setStreams(data["audioId"], data["subtitleId"])

	elif command == "setVolume":
		player.setVolume(int(data["volume"]))

	else:
		printl(f"unknown command: {command}", "DP_Remote::controlPlayer", "W")


def startPlayback(data, player=None):
	"""@param player: the one that plays another title now"""
	from .DP_Environment import environment
	environment.open()  # the player needs the skin

	globalvars.nextTitle = data
	if player is not None:
		player.leavePlayerConfirmed(True)

	if player is None or not player.startedByRemotePlayer:
		# one that was opened in the library does not call onPlayerClosed()
		globalvars.screenTries = SCREEN_TRIES
		openNextTitle()


def openNextTitle():
	"""Enigma2 crashes if something is opened while the screen on top still closes, the one of the standby too."""
	if globalvars.nextTitle is not None:
		if Standby.inStandby is None and globalvars.session.in_exec and getPlayerScreen() is None:
			data, globalvars.nextTitle = globalvars.nextTitle, None
			globalvars.liveTv = globalvars.session.nav.getCurrentlyPlayingServiceOrGroup()
			globalvars.library = Singleton().getPlexInstance()
			openPlayer(data)
		elif globalvars.screenTries > 0:
			globalvars.screenTries -= 1
			if globalvars.screenTimer is None:
				globalvars.screenTimer = eTimer()
				globalvars.screenTimer.callback.append(openNextTitle)
			globalvars.screenTimer.start(SCREEN_PAUSE, True)
		else:
			globalvars.nextTitle = globalvars.lastKey = None


def openPlayer(data):
	from .DP_Player import DP_Player

	Singleton().getPlexInstance(data["plexInstance"])  # the player takes its library from here
	globalvars.session.openWithCallback(onPlayerClosed, DP_Player, data["listViewList"], data["currentIndex"], data["libraryName"], data["autoPlayMode"], data["resumeMode"], data["playbackMode"], startOffset=data["startOffset"], subtitleData=data["subtitleData"], startedByRemotePlayer=True)


def onPlayerClosed(*answer):
	data, globalvars.nextTitle = globalvars.nextTitle, None
	if data is not None:
		openPlayer(data)
	else:
		globalvars.lastKey = None  # or the same title could not be sent again
		Singleton().getPlexInstance(globalvars.library)
		globalvars.library = None
		if globalvars.liveTv is not None:
			globalvars.session.nav.playService(globalvars.liveTv)
			globalvars.liveTv = None


def startNotifier():
	if globalvars.notifyWatcher is None:
		globalvars.notifyWatcher = eTimer()
		globalvars.notifyWatcher.callback.append(notifySubscribers)
	globalvars.notifyWatcher.start(1000, False)


def updateNotifier():
	if globalvars.notifyWatcher is not None and not globalvars.daemon.subMgr.subscribers:
		globalvars.notifyWatcher.stop()


def notifySubscribers():
	"""Also without a player, or the app never learns that the title is over."""
	player = getPlayerScreen()
	globalvars.daemon.subMgr.notify((player.getPlayer() or {}) if player is not None else {})
	updateNotifier()
