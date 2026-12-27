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
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from re import search
from xml.sax.saxutils import quoteattr

from .DPH_Common import fireAndForget, getPlexHeaders, getUUID, getXMLHeader, printl2 as printl


class SubscriptionManager:
	"""Tells the apps what the player does. Everything here runs on the main loop."""

	CONTROLLABLE = "playPause,play,stop,skipPrevious,skipNext,volume,stepBack,stepForward,seekTo"
	STREAMS = "audioStream,subtitleStream"
	SILENCE = 30  # seconds without a sign of an app until it is forgotten

	def __init__(self, session=None):
		self.session = session
		self.subscribers = {}

	@staticmethod
	def findPlayer(session):
		"""@return: the player, also the one below a menu or a message"""
		screens = [session.current_dialog] + [x[0] for x in reversed(session.dialog_stack)] if session is not None else []
		return next((x for x in screens if hasattr(x, "getPlayerState")), None)

	def msg(self, players):
		"""@param players: what DP_Player.getPlayer() says, {} without a player"""
		player = self.findPlayer(self.session) if players else None
		state = (player.getPlayerState() or {}) if player is not None else {}
		kind = next((x.get("type") for x in players.values()), None)
		location = f"fullScreen{kind.capitalize()}" if kind else "navigation"

		text = f'{getXMLHeader()}<MediaContainer commandID="INSERTCOMMANDID" location="{location}">'
		for name in ("music", "photo"):
			text += f"<Timeline seekRange='0-0' state='stopped' time='0' type='{name}'></Timeline>"
		text += "\r\n" + self.getTimelineXML(location, state, player.getVolume() if state else 0)
		return f"{text}\r\n</MediaContainer>"

	def getTimelineXML(self, location, state, volume):
		values = {"location": location, "state": state.get("state", "stopped"), "time": state.get("progress", 0), "type": "video"}
		if state:
			protocol, address, port, machineIdentifier = state["server"]
			key = state["lastKey"]
			number = search(r"[0-9]+$", key)
			values.update({
				"duration": state["duration"],
				"seekRange": f"0-{state['duration']}",
				"controllable": f"{self.CONTROLLABLE},{self.STREAMS}" if state.get("streams") else self.CONTROLLABLE,
				"machineIdentifier": machineIdentifier or getUUID(),
				"protocol": protocol,
				"address": address,
				"port": port,
				"guid": "11111",
				"containerKey": key,
				"key": key,
				"volume": volume,
				"shuffle": 0
			})
			values.update(state.get("streams") or {})
			values.update(state.get("queue") or {})
			if number:
				values["ratingKey"] = number.group()
		return f"<Timeline {' '.join(f'{x}={quoteattr(str(y))}' for x, y in values.items())}/>"

	def updateCommandID(self, uuid, commandID):
		if commandID and uuid in self.subscribers:
			self.subscribers[uuid].commandID = int(commandID)
			self.subscribers[uuid].age = 0  # it is still there

	def notify(self, players):
		self.subscribers = {x: y for x, y in self.subscribers.items() if y.age <= self.SILENCE}
		if self.subscribers:
			text = self.msg(players)
			for subscriber in self.subscribers.values():
				subscriber.tell(text, not players)

	def addSubscriber(self, protocol, host, port, uuid, commandID):
		self.subscribers[uuid or host] = Subscriber(protocol, host, port, uuid, commandID)

	def removeSubscriber(self, name):
		"""@param name: what the app calls itself, or its address"""
		self.subscribers = {x: y for x, y in self.subscribers.items() if name not in (x, y.host)}


class Subscriber:
	def __init__(self, protocol, host, port, uuid, commandID):
		self.protocol = protocol or "http"
		self.host = host
		self.port = port or 32400
		self.uuid = uuid or host
		self.commandID = int(commandID)
		self.knowsTheEnd = False
		self.age = 0

	def tell(self, text, isOver):
		self.age += 1
		isNews = not (isOver and self.knowsTheEnd)
		self.knowsTheEnd = isOver
		if isNews:
			text = text.replace("INSERTCOMMANDID", str(self.commandID))
			printl(f"sending xml to subscriber {self.uuid}: {text}", self, "D")
			# a phone that is asleep does not answer, and this is the main loop
			fireAndForget(lambda: requests.post(self.host, self.port, "/:/timeline", text.encode("utf-8"), getPlexHeaders(), self.protocol))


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
