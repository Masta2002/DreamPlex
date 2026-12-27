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

from .DPH_Common import getMyIp, printl2 as printl
from .DPH_PlexGdm import PlexGdm
from .DPH_RemoteHandler import RemoteHandler
from .DPH_SubscriptionManager import SubscriptionManager


class HttpDaemon:
	"""Answers the apps that use the receiver as a player."""

	httpd = None
	client = None
	isRunning = False

	def __init__(self, session):
		self.session = session
		self.commands = deque()  # filled on the left and read on the right: the oldest first
		self.pump = ePythonMessagePump()  # wakes the main loop, the command waits in the queue
		self.subMgr = SubscriptionManager(session)

	def start(self):
		"""@return: False if there is no network yet, then it can be tried again"""
		if not getMyIp():
			return False

		try:
			self.client = PlexGdm()
			self.client.setClientDetails()
			self.client.start_registration(daemon=True)
			self.isRunning = True
		except Exception as e:
			printl(f"the search of the apps can not be answered: {e}", self, "W")
			return True

		# daemon: nobody stops it when the setting was turned off meanwhile, and
		# enigma2 waited for it at its own end
		Thread(target=self.run, daemon=True).start()
		return True

	def stop(self):
		if self.client is not None:
			self.client.stop_all()

		if self.httpd is not None:
			self.httpd.shutdown()

	def run(self):
		class Handler(RemoteHandler):
			protocol_version = "HTTP/1.0"
			session = self.session
			subMgr = self.subMgr
			playerCallback = self.addCommand

		address = "", config.plugins.dreamplex.remotePort.value
		try:
			self.httpd = self.openPort(address, Handler)
		except OSError as e:  # another program has the port
			printl(f"no remote control by apps, port {address[1]}: {e}", self, "W")
			self.isRunning = False
			if self.client is not None:
				self.client.stop_all()  # or the apps would show a player that does not answer
			return

		printl(f"Serving HTTP on port {address[1]}", self, "D")
		with self.httpd:
			self.httpd.serve_forever()

	def openPort(self, address, handler):
		return ThreadingHTTPServer(address, handler)  # an app that waits does not hold up the others

	def addCommand(self, data):
		self.commands.appendleft(data)
		self.pump.send(0)
