"""
PlexGDM.py - Version 0.2

__author__ = 'DHJ (hippojay) <plex@h-jay.com>'

(c)jbleyel 2021 -> python3 compat fixes

This class implements the Plex GDM (G'Day Mate) protocol to discover
local Plex Media Servers.  Also allow client registration into all local
media servers.


This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
MA 02110-1301, USA.
"""
import socket
import struct
import threading
from time import sleep
from urllib.request import urlopen

from Components.config import config

from .__common__ import printl2 as printl, getUUID, getBoxInformation, getVersion, getMyIp


class PlexGdm:
	# line of the answer of a server: what it is called here
	FIELDS = {"Content-Type": "content-type", "Resource-Identifier": "uuid", "Name": "serverName", "Port": "port", "Updated-At": "updated", "Version": "version", "Server-Class": "class"}

	def __init__(self):
		self.discover_message = 'M-SEARCH * HTTP/1.0'
		self.client_header = '* HTTP/1.0'
		self.client_data = None
		self.client_id = None

		self._multicast_address = '239.0.0.250'
		self.discover_group = (self._multicast_address, 32414)
		self.client_register_group = (self._multicast_address, 32413)
		self.client_update_port = 32412

		self.server_list = []
		self.discovery_interval = 120

		self._discovery_is_running = False
		self._registration_is_running = False

		self.discovery_complete = False
		self.client_registered = False
		self.discoveryStopped = threading.Event()

	def setClientDetails(self):
		gBoxType = getBoxInformation()
		self.client_id = str(getUUID())

		self.client_data = "Content-Type: plex/media-player\n"
		self.client_data += f"Resource-Identifier: {self.client_id}\n"
		self.client_data += f"Name: {config.plugins.dreamplex.boxName.value}\n"
		self.client_data += f"Port: {config.plugins.dreamplex.remotePort.value}\n"
		self.client_data += f"Product: {gBoxType[1]} ({getMyIp()})\n"
		self.client_data += f"Version: {getVersion()}\n"
		self.client_data += "Protocol: plex\n"
		self.client_data += "Protocol-Version: 1\n"
		self.client_data += "Protocol-Capabilities: playback, navigation\n"
		self.client_data += "Device-Class: stb\n"

	def client_update(self):
		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as update_sock:
			try:
				update_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
				update_sock.bind(('0.0.0.0', self.client_update_port))
				update_sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
				update_sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(self._multicast_address) + socket.inet_aton('0.0.0.0'))
			except OSError as e:
				printl(f"Error: Unable to listen on port [{self.client_update_port}] - client will not be registered: {e}", self, "W")
				return

			update_sock.settimeout(0.5)  # how long stop_registration() waits at most
			self.sendTo(update_sock, f"HELLO {self.client_header}\n{self.client_data}", self.client_register_group)

			# now, listen for client discovery requests and respond
			while self._registration_is_running:
				try:
					data, addr = update_sock.recvfrom(1024)
				except TimeoutError:
					continue
				except OSError as e:
					printl(f"Error: Unable to receive: {e}", self, "D")
					sleep(0.5)
					continue

				if b"M-SEARCH * HTTP/1." in data:
					self.sendTo(update_sock, f"HTTP/1.0 200 OK\n{self.client_data}", addr)
					self.client_registered = True

			printl("Client Update loop stopped", self, "D")

			# when we are finished, then send a final goodbye message to deregister cleanly
			self.sendTo(update_sock, f"BYE {self.client_header}\n{self.client_data}", self.client_register_group)
			self.client_registered = False

	def sendTo(self, sock, text, address):
		printl(f"Sending registration data to {address}: {text}", self, "D")
		try:
			sock.sendto(text.encode(), address)
		except OSError as e:
			printl(f"Error: Unable to send registration data: {e}", self, "W")

	def check_client_registration(self):
		if self.client_registered and self.discovery_complete:

			if not self.server_list:
				printl("Server list is empty. Unable to check", self, "D")

				return False

			try:
				media_server = self.server_list[0]['server']
				media_port = self.server_list[0]['port']

				printl(f"Checking server [{media_server}] on port [{media_port}]", self, "D")
				with urlopen(f"http://{media_server}:{media_port}/clients", timeout=5) as answer:
					client_result = answer.read().decode("utf-8", "replace")
				if self.client_id in client_result:
					printl("Client registration successful", self, "D")
					printl(f"Client data is: {client_result}", self, "D")

					return True
				else:
					printl("Client registration not found", self, "D")
					printl(f"Client data is: {client_result}", self, "D")

			except Exception as e:
				printl(f"Unable to check status: {e}", self, "D")

		return False

	def getServerList(self):
		return self.server_list

	def discover(self):
		answers = []
		try:
			with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
				# Set a timeout so the socket does not block indefinitely
				sock.settimeout(0.6)

				# Set the time-to-live for messages to 1 for local network
				sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, struct.pack('b', 1))

				printl(f"Sending discovery messages: {self.discover_message}", self, "D")
				sock.sendto(self.discover_message.encode(), self.discover_group)

				# Look for responses from all recipients
				while not self.discoveryStopped.is_set():
					try:
						data, server = sock.recvfrom(1024)
					except TimeoutError:
						break
					printl(f"Received data from {server}: {data}", self, "D")
					answers.append((server[0], data.decode("utf-8", "replace")))
		except OSError as e:  # no network
			printl(f"Unable to look for servers: {e}", self, "W")
			return

		self.server_list = [self.getServer(address, text) for address, text in answers if "200 OK" in text]
		self.discovery_complete = True  # last: who waits for it reads the list next
		printl(f"Servers discovered: {[x.get('serverName') for x in self.server_list]}", self, "D")

	def getServer(self, address, text):
		server = {'server': address, 'discovery': "auto", 'owned': '1', 'master': 1, 'role': 'master', 'class': None}
		for line in text.split('\n'):
			name, separator, value = line.partition(':')
			if name.strip() in self.FIELDS:
				server[self.FIELDS[name.strip()]] = value.strip()
		return server

	def stop_all(self):
		self.stop_discovery()
		self.stop_registration()

	def stop_discovery(self):
		if self._discovery_is_running:
			printl("Discovery shutting down", self, "D")
			self._discovery_is_running = False
			self.discoveryStopped.set()
			self.discover_t.join()
			del self.discover_t
		else:
			printl("Discovery not running", self, "D")

	def stop_registration(self):
		if self._registration_is_running:
			printl("Registration shutting down", self, "D")
			self._registration_is_running = False
			self.register_t.join()
			del self.register_t
		else:
			printl("Registration not running", self, "D")

	def run_discovery_loop(self):
		self.discover()
		while not self.discoveryStopped.wait(self.discovery_interval):
			self.discover()

	def start_discovery(self, daemon=False):
		if not self._discovery_is_running:
			printl("Discovery starting up", self, "D")
			self._discovery_is_running = True
			self.discoveryStopped.clear()
			self.discover_t = threading.Thread(target=self.run_discovery_loop, daemon=daemon)
			self.discover_t.start()
		else:
			printl("Discovery already running", self, "D")

	def start_registration(self, daemon=False):
		if not self._registration_is_running:
			printl("Registration starting up", self, "D")
			self._registration_is_running = True
			self.register_t = threading.Thread(target=self.client_update, daemon=daemon)
			self.register_t.start()
		else:
			printl("Registration already running", self, "D")
