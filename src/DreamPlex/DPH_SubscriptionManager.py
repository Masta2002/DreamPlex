"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Based on XBMCLocalProxy 0.1 Copyright 2011 Torben Gerkensmeyer
Based on PleXBMC Remote Helper 0.2 Copyright 2013 Hippojay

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
import re
import threading
from http.client import HTTPConnection, HTTPException, HTTPSConnection

from .__common__ import printl2 as printl, fireAndForget, getUUID, getPlexHeaders, getXMLHeader


class SubscriptionManager:
	def __init__(self):
		self.lock = threading.RLock()
		self.subscribers = {}
		self.lastkey = ""
		self.volume = 0
		self.machineIdentifier = ""  # of the server the title comes from
		self.server = ""
		self.protocol = "http"
		self.port = ""
		self.progressFromEnigma2 = 0
		self.playerStateFromEnigma2 = "stopped"
		self.durationFromEnigma2 = 0
		self.session = None

	def getVolume(self):
		self.volume = self.session.current_dialog.getVolume()

	def msg(self, players):
		msg = getXMLHeader()
		self.updatePlayerState()
		msg += '<MediaContainer commandID="INSERTCOMMANDID"'

		if players:
			self.getVolume()
			maintype = "music"
			for p in players.values():
				maintype = p.get('type')
			self.mainlocation = f"fullScreen{maintype[0:1].upper()}{maintype[1:].lower()}"
		else:
			self.mainlocation = "navigation"
		msg += f' location="{self.mainlocation}">'

		msg += "<Timeline seekRange='0-0' state='stopped' time='0' type='music'></Timeline>"
		msg += "<Timeline seekRange='0-0' state='stopped' time='0' type='photo'></Timeline>"
		msg += self.getTimelineXML(self.getVideoPlayerId(players), "video")
		msg += "\r\n</MediaContainer>"
		return msg

	def updatePlayerState(self):
		try:
			e2params = self.session.current_dialog.getPlayerState()
			if e2params:
				self.progressFromEnigma2 = e2params['progress']
				self.playerStateFromEnigma2 = e2params["state"]
				self.durationFromEnigma2 = e2params["duration"]
				self.lastkey = e2params["lastKey"]
				self.protocol, self.server, self.port, self.machineIdentifier = e2params["server"]
		except Exception:
			pass

	def getTimelineXML(self, playerid, ptype):
		if playerid > 0:
			state = self.playerStateFromEnigma2
			time = self.progressFromEnigma2
		else:
			state = "stopped"
			time = 0

		ret = "\r\n" + f'<Timeline location="{self.mainlocation}" state="{state}" time="{time}" type="{ptype}"'

		if playerid > 0:
			ret += f' duration="{self.durationFromEnigma2}"'
			ret += f' seekRange="0-{self.durationFromEnigma2}"'
			ret += f' controllable="{self.controllable()}"'
			ret += f' machineIdentifier="{self.machineIdentifier or getUUID()}"'
			ret += f' protocol="{self.protocol}"'
			ret += f' address="{self.server}"'
			ret += f' port="{self.port}"'
			ret += ' guid="11111"'
			ret += ' containerKey="%s"' % (self.lastkey or "/library/metadata/900000")
			ret += ' key="%s"' % (self.lastkey or "/library/metadata/900000")
			m = re.search(r'(\d+)$', self.lastkey)
			if m:
				ret += f' ratingKey="{m.group()}"'
			ret += f' volume="{self.volume}"'
			ret += ' shuffle="0"'

		ret += '/>'
		return ret

	def updateCommandID(self, uuid, commandID):
		if commandID and self.subscribers.get(uuid, False):
			self.subscribers[uuid].commandID = int(commandID)
			self.subscribers[uuid].age = 0  # it is still there

	def notify(self, players, event=False):
		self.cleanup()

		# fetch the message, subscribers or not, since the server
		# will need the info anyway
		msg = self.msg(players)

		if self.subscribers:
			with self.lock:
				for sub in self.subscribers.values():
					sub.send_update(msg, len(players) == 0)

		return True

	def controllable(self):
		return "playPause,play,stop,skipPrevious,skipNext,volume,stepBack,stepForward,seekTo"

	def addSubscriber(self, protocol, host, port, uuid, commandID):
		sub = Subscriber(protocol, host, port, uuid, commandID)
		with self.lock:
			self.subscribers[sub.uuid] = sub
		return sub

	def getSubscribersList(self):
		return self.subscribers

	def removeSubscriber(self, uuid):
		with self.lock:
			for sub in list(self.subscribers.values()):
				if uuid in (sub.uuid, sub.host):
					del self.subscribers[sub.uuid]

	def cleanup(self):
		with self.lock:
			for sub in list(self.subscribers.values()):
				if sub.age > 30:
					del self.subscribers[sub.uuid]

	def getVideoPlayerId(self, players):
		return players.get("video", {}).get('playerid', 0)


class Subscriber:
	def __init__(self, protocol, host, port, uuid, commandID):
		self.protocol = protocol or "http"
		self.host = host
		self.port = port or 32400
		self.uuid = uuid or host
		self.commandID = int(commandID) or 0
		self.navlocationsent = False
		self.age = 0

	def __eq__(self, other):
		return self.uuid == other.uuid

	def tostr(self):
		return "uuid=%s,commandID=%i" % (self.uuid, self.commandID)

	def send_update(self, msg, is_nav):
		self.age += 1
		if not is_nav:
			self.navlocationsent = False
		elif self.navlocationsent:
			return True
		else:
			self.navlocationsent = True
		msg = re.sub(r"INSERTCOMMANDID", str(self.commandID), msg)
		printl(f"sending xml to subscriber {self.tostr()}: {msg}", self, "D")
		# a phone that is asleep does not answer, and this is the main loop
		fireAndForget(lambda: requests.post(self.host, self.port, "/:/timeline", msg.encode("utf-8"), getPlexHeaders(), self.protocol))


class RequestMgr:
	def post(self, host, port, path, body, header, protocol="http"):
		connection = (HTTPSConnection if protocol == "https" else HTTPConnection)(host, port, timeout=5)
		try:
			connection.request("POST", path, body, header)
			answer = connection.getresponse()
			if answer.status >= 400:  # the apps for iOS answer 404 no matter what
				printl(f"HTTP response error: {answer.status}", self, "D")
		except (OSError, HTTPException) as e:
			printl(f"unable to connect to {host}: {e}", self, "W")
		finally:
			connection.close()


requests = RequestMgr()
