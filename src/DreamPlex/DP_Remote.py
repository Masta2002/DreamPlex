# -*- coding: utf-8 -*-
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

from .__common__ import getLiveTv, printl2 as printl, saveLiveTv
from .DP_Player import DP_Player
from .DPH_RemoteListener import HttpDeamon


class GlobalVars:
	def __init__(self):
		self.lastKey = None
		self.global_session = None
		self.HttpDeamonThread = None
		self.HttpDeamonThreadConn = None
		self.HttpDeamonStarted = False
		self.notifyWatcher = None
		self.notifyWatcherConn = None


globalvars = GlobalVars()

#===========================================================================
#
#===========================================================================


def startRemoteDeamon(session):
	globalvars.global_session = session

	globalvars.HttpDeamonThread = HttpDeamon()

	globalvars.HttpDeamonThread.PlayerDataPump.recv_msg.get().append(gotThreadMsg)

	globalvars.HttpDeamonThread.prepareDeamon() # we just prepare. we are starting only on networkStart with HttpDeamonThread.setSession
	globalvars.HttpDeamonStarted = globalvars.HttpDeamonThread.getDeamonState()[1]

	if globalvars.HttpDeamonStarted:
		globalvars.HttpDeamonThread.setSession(globalvars.global_session)

#===========================================================================
#
#===========================================================================


def stopRemoteDeamon():
	if globalvars.HttpDeamonStarted:
		globalvars.HttpDeamonThread.stopRemoteDeamon()

#===========================================================================
#
#===========================================================================


def getHttpDeamonInformation():
	return globalvars.HttpDeamonThread.getDeamonState()


#===========================================================================
# msg as second params is needed -. do not remove even if it is not used
# form outside!!!!
#===========================================================================
# noinspection PyUnusedLocal


def gotThreadMsg(msg):
	_msg = globalvars.HttpDeamonThread.PlayerData.pop()

	data = _msg[0]
	printl(f"remote command: {data}", "DP_Remote::gotThreadMsg", "D")

	# first we check if we are standby and exit this if needed
	if Standby.inStandby is not None:
		Standby.inStandby.Power()

	if "command" in data:
		command = data["command"]
		if command == "startNotifier":
			startNotifier()

		elif command == "playMedia":
			if data["currentKey"] != globalvars.lastKey:
				startPlayback(data)
			else:
				printl("this title is playing already", "DP_Remote::gotThreadMsg", "D")

			globalvars.lastKey = data["currentKey"]

		elif command == "showError":
			Notifications.AddNotification(MessageBox, data["message"], type=MessageBox.TYPE_INFO, timeout=10)

		elif command == "pause":
			if isinstance(globalvars.global_session.current_dialog, DP_Player):
				globalvars.global_session.current_dialog.pauseService()

		elif command == "play":
			if isinstance(globalvars.global_session.current_dialog, DP_Player):
				globalvars.global_session.current_dialog.unPauseService()

		elif command == "skipNext":
			globalvars.global_session.current_dialog.playNextEntry()

		elif command == "skipPrevious":
			globalvars.global_session.current_dialog.playPreviousEntry()

		elif command == "stepForward":
			globalvars.global_session.current_dialog.seekFwd()

		elif command == "stepBack":
			globalvars.global_session.current_dialog.seekBack()

		elif command == "seekTo":
			offset = int(data["offset"]) * 90000
			globalvars.global_session.current_dialog.doSeek(offset)

		elif command == "setVolume":
			if isinstance(globalvars.global_session.current_dialog, DP_Player):
				globalvars.global_session.current_dialog.setVolume(int(data["volume"]))

		elif command == "stop":
			globalvars.lastKey = None
			stopPlayback(restartLiveTv=True)

		elif command == "addSubscriber":
			protocol = data["protocol"]
			host = data["host"]
			port = data["port"]
			uuid = data["uuid"]
			commandID = data["commandID"]

			globalvars.HttpDeamonThread.addSubscriber(protocol, host, port, uuid, commandID)
			startNotifier()

		elif command == "removeSubscriber":
			uuid = data["uuid"]

			globalvars.HttpDeamonThread.removeSubscriber(uuid)
			updateNotifier()

		elif command == "updateCommandId":
			uuid = data["uuid"]
			commandID = data["commandID"]
			globalvars.HttpDeamonThread.updateCommandID(uuid, commandID)

		elif command == "idle":
			pass

		else:
			# not handled command
			printl(f"unknown command: {command}", "DP_Remote::gotThreadMsg", "W")

#===========================================================================
#
#===========================================================================


def startPlayback(data, stopPlaybackFirst=False):
	from .DP_Environment import environment
	environment.open()  # the player needs the skin

	listViewList = data["listViewList"]
	currentIndex = data["currentIndex"]
	libraryName = data["libraryName"]
	autoPlayMode = data["autoPlayMode"]
	resumeMode = data["resumeMode"]
	playbackMode = data["playbackMode"]
	forceResume = data["forceResume"]
	subtitleData = data["subtitleData"]

	if stopPlaybackFirst:
		stopPlayback()

	# save liveTvData
	saveLiveTv(globalvars.global_session.nav.getCurrentlyPlayingServiceReference())

	if not isinstance(globalvars.global_session.current_dialog, DP_Player):
		# now we start the player
		globalvars.global_session.open(DP_Player, listViewList, currentIndex, libraryName, autoPlayMode, resumeMode, playbackMode, forceResume=forceResume, subtitleData=subtitleData, startedByRemotePlayer=True)

#===========================================================================
#
#===========================================================================


def stopPlayback(restartLiveTv=False):

	if isinstance(globalvars.global_session.current_dialog, DP_Player):
		globalvars.global_session.current_dialog.leavePlayerConfirmed(True)
		globalvars.global_session.current_dialog.close((True,))

	if restartLiveTv:
		restartLiveTvNow()

#===========================================================================
#
#===========================================================================


def restartLiveTvNow():
	globalvars.global_session.nav.playService(getLiveTv())

#===========================================================================
#
#===========================================================================


def startNotifier():

	globalvars.notifyWatcher = eTimer()
	globalvars.notifyWatcher.callback.append(notifySubscribers)
	globalvars.notifyWatcher.start(1000, False)

#===========================================================================
#
#===========================================================================


def updateNotifier():
	if globalvars.notifyWatcher is not None:
		players = getPlayer()
		if not players:
			globalvars.notifyWatcher.stop()

#===========================================================================
#
#===========================================================================


def notifySubscribers():
	players = getPlayer()

	if players:
		globalvars.HttpDeamonThread.notifySubscribers(players)

#===========================================================================
#
#===========================================================================


def getPlayer():
	ret = None

	try:
		ret = {}
		ret = globalvars.global_session.current_dialog.getPlayer()
	except Exception:
		pass

	return ret

#===========================================================================
#
