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
from collections import deque
from http.server import ThreadingHTTPServer
from threading import Thread

from enigma import ePythonMessagePump

from Components.config import config

from .DPH_PlexGdm import PlexGdm
from .DPH_RemoteHandler import RemoteHandler
from .DPH_SubscriptionManager import SubscriptionManager

from .__common__ import printl2 as printl, getMyIp


class HttpDeamon(Thread):

	session = None
	httpd = None
	deamonState = None
	registered = False

	def __init__(self):
		self.playerData = deque()  # filled on the left and read on the right: the oldest first
		self.playerDataPump = ePythonMessagePump()
		self.subMgr = SubscriptionManager()

	def getPlayerDataPump(self):
		return self.playerDataPump

	def getPlayerDataQueue(self):
		return self.playerData

	def setSession(self, session):
		self.session = session
		self.subMgr.session = session
		self.start()

	#PROPERTIES
	PlayerDataPump = property(getPlayerDataPump)
	PlayerData = property(getPlayerDataQueue)

	def notifySubscribers(self, players):
		self.subMgr.notify(players)

	def addSubscriber(self, protocol, host, port, uuid, commandID):
		self.subMgr.addSubscriber(protocol, host, port, uuid, commandID)

	def getSubscribersList(self):
		return self.subMgr.getSubscribersList()

	def removeSubscriber(self, uuid):
		self.subMgr.removeSubscriber(uuid)

	def updateCommandID(self, uuid, commandID):
		self.subMgr.updateCommandID(uuid, commandID)

	def prepareDeamon(self):
		# daemon: nobody stops it when the setting was turned off meanwhile, and
		# enigma2 waited for it at its own end
		Thread.__init__(self, daemon=True)

		self.HandlerClass = RemoteHandler
		self.ServerClass = ThreadingHTTPServer  # an app that waits does not hold up the others
		self.protocol = "HTTP/1.0"
		self.myIp = getMyIp()

		if not self.myIp:
			self.deamonState = False
			return

		try:
			# this starts updatemechanism to show up as player in devices like ios
			self.client = PlexGdm()
			self.client.setClientDetails()
			self.client.start_registration(daemon=True)
		except Exception as e:
			printl(f"the search of the apps can not be answered: {e}", self, "W")
			self.deamonState = False
			return

		if self.client.check_client_registration():
			self.registered = True
			printl("Successfully registered", self, "D")
		else:
			self.registered = False
			printl("Unsuccessfully registered", self, "D")

		self.deamonState = True

	def getDeamonState(self):
		return self.registered, self.deamonState

	def stopRemoteDeamon(self):
		self.client.stop_all()

		if self.httpd is not None:
			self.httpd.shutdown()

	def run(self):
		server_address = ("", config.plugins.dreamplex.remotePort.value)

		self.HandlerClass.protocol_version = self.protocol
		self.HandlerClass.session = self.session
		self.HandlerClass.subMgr = self.subMgr
		self.HandlerClass.playerCallback = self.nowDoIt
		try:
			self.httpd = self.ServerClass(server_address, self.HandlerClass)
		except OSError as e:  # another program has the port
			printl(f"no remote control by apps, port {server_address[1]}: {e}", self, "W")
			self.deamonState = False
			return

		printl(f"Serving HTTP on port {server_address[1]}", self, "D")
		with self.httpd:
			self.httpd.serve_forever()

	def nowDoIt(self, data):
		self.playerData.appendleft((data,))
		self.playerDataPump.send(0)
