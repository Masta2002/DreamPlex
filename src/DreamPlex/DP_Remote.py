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

from .__common__ import printl2 as printl
from .DP_Player import DP_Player
from .DPH_RemoteListener import HttpDeamon

PTS = 90000
STEP_FORWARD, STEP_BACK = 30, 15  # seconds, as in the app


class GlobalVars:
	def __init__(self):
		self.lastKey = None
		self.liveTv = None  # what was on before the app sent a title
		self.nextTitle = None  # waits for the player to close
		self.global_session = None
		self.HttpDeamonThread = None
		self.HttpDeamonStarted = False
		self.notifyWatcher = None
		self.localTimer = None


globalvars = GlobalVars()


def startRemoteDeamon(session):
	globalvars.global_session = session

	globalvars.HttpDeamonThread = HttpDeamon()

	globalvars.HttpDeamonThread.PlayerDataPump.recv_msg.get().append(gotThreadMsg)

	globalvars.HttpDeamonThread.prepareDeamon()  # we just prepare. we are starting only on networkStart with HttpDeamonThread.setSession
	globalvars.HttpDeamonStarted = globalvars.HttpDeamonThread.getDeamonState()[1]

	if globalvars.HttpDeamonStarted:
		globalvars.HttpDeamonThread.setSession(globalvars.global_session)


def stopRemoteDeamon():
	if globalvars.HttpDeamonStarted:
		globalvars.HttpDeamonThread.stopRemoteDeamon()


def getHttpDeamonInformation():
	# it starts with enigma2: turned on in the settings a moment ago there is none
	return globalvars.HttpDeamonThread.getDeamonState() if globalvars.HttpDeamonThread is not None else (False, False)


def gotThreadMsg(msg):
	"""The pump hands a message over, it is not used: the command waits in the queue."""
	data = globalvars.HttpDeamonThread.PlayerData.pop()[0]
	printl(f"remote command: {data}", "DP_Remote::gotThreadMsg", "D")

	command = data.get("command")
	player = globalvars.global_session.current_dialog if globalvars.global_session is not None else None
	if not isinstance(player, DP_Player):
		player = None

	if command in ("playMedia", "showError") and Standby.inStandby is not None:
		# only what somebody wants to see. The app asks for the state every second
		Standby.inStandby.Power()

	if command == "startNotifier":
		startNotifier()

	elif command == "playMedia":
		if player is not None and data["currentKey"] == globalvars.lastKey:
			printl("this title is playing already", "DP_Remote::gotThreadMsg", "D")
		else:
			startPlayback(data, stopPlaybackFirst=player is not None)
		globalvars.lastKey = data["currentKey"]

	elif command == "showError":
		Notifications.AddNotification(MessageBox, data["message"], type=MessageBox.TYPE_INFO, timeout=10)

	elif command == "addSubscriber":
		globalvars.HttpDeamonThread.addSubscriber(data["protocol"], data["host"], data["port"], data["uuid"], data["commandID"])
		startNotifier()

	elif command == "removeSubscriber":
		globalvars.HttpDeamonThread.removeSubscriber(data["uuid"])
		updateNotifier()

	elif command == "updateCommandId":
		globalvars.HttpDeamonThread.updateCommandID(data["uuid"], data["commandID"])

	elif command == "stop":
		globalvars.lastKey = None
		stopPlayback()

	elif player is None:
		pass

	elif command == "pause":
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

	elif command == "setVolume":
		player.setVolume(int(data["volume"]))

	else:
		printl(f"unknown command: {command}", "DP_Remote::gotThreadMsg", "W")


def startPlayback(data, stopPlaybackFirst=False):
	from .DP_Environment import environment
	environment.open()  # the player needs the skin

	if stopPlaybackFirst and not globalvars.global_session.current_dialog.startedByRemotePlayer:
		# opened in the library, so nobody calls onPlayerClosed(): the title
		# would wait there and start after the next one that was sent
		globalvars.nextTitle = data
		stopPlayback()
		if globalvars.localTimer is None:
			globalvars.localTimer = eTimer()
			globalvars.localTimer.callback.append(openAfterLocalPlayer)
		globalvars.localTimer.start(200, True)
	elif stopPlaybackFirst:
		# the player closes on the next turn of the main loop
		globalvars.nextTitle = data
		stopPlayback()
	else:
		globalvars.nextTitle = None
		globalvars.liveTv = globalvars.global_session.nav.getCurrentlyPlayingServiceReference()
		openPlayer(data)


def openAfterLocalPlayer():
	"""The library is on top again and has brought back what it shows."""
	data, globalvars.nextTitle = globalvars.nextTitle, None
	if data is not None:
		startPlayback(data)


def openPlayer(data):
	globalvars.global_session.openWithCallback(onPlayerClosed, DP_Player, data["listViewList"], data["currentIndex"], data["libraryName"], data["autoPlayMode"], data["resumeMode"], data["playbackMode"], forceResume=data["forceResume"], subtitleData=data["subtitleData"], startedByRemotePlayer=True)


def onPlayerClosed(*answer):
	data, globalvars.nextTitle = globalvars.nextTitle, None
	if data is not None:
		openPlayer(data)
	else:
		globalvars.lastKey = None  # or the same title could not be sent again
		if globalvars.liveTv is not None:
			globalvars.global_session.nav.playService(globalvars.liveTv)
			globalvars.liveTv = None


def stopPlayback():
	if isinstance(globalvars.global_session.current_dialog, DP_Player):
		globalvars.global_session.current_dialog.leavePlayerConfirmed(True)


def startNotifier():
	if globalvars.notifyWatcher is None:
		globalvars.notifyWatcher = eTimer()
		globalvars.notifyWatcher.callback.append(notifySubscribers)
	globalvars.notifyWatcher.start(1000, False)


def updateNotifier():
	if globalvars.notifyWatcher is not None and not globalvars.HttpDeamonThread.getSubscribersList():
		globalvars.notifyWatcher.stop()


def notifySubscribers():
	"""Also without a player, or the app never learns that the title is over."""
	globalvars.HttpDeamonThread.notifySubscribers(getPlayer())
	updateNotifier()


def getPlayer():
	dialog = globalvars.global_session.current_dialog
	return (dialog.getPlayer() or {}) if isinstance(dialog, DP_Player) else {}
