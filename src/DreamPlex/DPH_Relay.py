"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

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

from Components.config import config

from .DPH_Common import printl2 as printl


class Relays:
	"""
	The way round over plex.tv, for a server that can not be reached from
	outside. It is slow (1 to 2 Mbit/s) and only for https.
	"""

	TIMEOUT = 4

	def __init__(self):
		self.addresses = {}  # address of a server: the one to use now

	def forget(self):
		self.addresses = {}

	def isReachable(self, address):
		host, port = address.rsplit(":", 1)
		try:
			create_connection((host.strip("[]"), int(port)), timeout=self.TIMEOUT).close()
			return True
		except (OSError, ValueError) as e:
			printl(f"{address}: {e}", self, "I")
			return False

	def find(self, plexInstance, machineIdentifier):
		tree = plexInstance.getXmlTreeFromPlex("/api/resources?includeHttps=1&includeRelay=1")
		if tree is not False:
			for device in tree.iter("Device"):
				if device.get("clientIdentifier") == machineIdentifier:
					for connection in device.iter("Connection"):
						address = (connection.get("uri") or "").partition("https://")[2].strip("/")
						if connection.get("relay") == "1" and address:
							return address
		return None

	def getAddress(self, plexInstance, address, machineIdentifier):
		"""@return: address, or the way round if nobody answers there"""
		if not machineIdentifier or not config.plugins.dreamplex.useRelay.value:
			return address
		addresses = self.addresses  # another thread may call forget() meanwhile
		if address not in addresses:
			relay = None if self.isReachable(address) else self.find(plexInstance, machineIdentifier)
			addresses[address] = relay or address
		return addresses[address]

	def getUrl(self, url):
		"""The names at plex.direct are made for the certificates, there is no http."""
		return f"https://{url[7:]}" if url.startswith("http://") and url[7:].split("/")[0].split(":")[0].endswith(".plex.direct") else url


relays = Relays()
