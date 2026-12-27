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
from json import loads
from socket import AF_INET, SO_BROADCAST, SOCK_DGRAM, socket, SOL_SOCKET
from time import monotonic
from urllib.parse import urlsplit

from .DPH_Common import printl2 as printl


class MediaBrowserFinder:
	"""Jellyfin and Emby servers in the local network. Each answers only its own question."""

	PORT, DEFAULT_PORT = 7359, 8096
	QUESTIONS = {"jellyfin": b"who is JellyfinServer?", "emby": b"who is EmbyServer?"}
	SECONDS = 3

	def search(self, kinds=tuple(QUESTIONS)):
		"""Not on the main loop. @return: list of dict with kind, serverName, server and port"""
		found = {}
		for kind in kinds:
			try:
				with socket(AF_INET, SOCK_DGRAM) as connection:
					connection.setsockopt(SOL_SOCKET, SO_BROADCAST, 1)
					connection.sendto(self.QUESTIONS[kind], ("255.255.255.255", self.PORT))
					end = monotonic() + self.SECONDS / 2
					while end > monotonic():
						connection.settimeout(max(0.05, end - monotonic()))
						answer, address = connection.recvfrom(4096)
						server = self.read(answer, address[0], kind)
						if server:
							found[(server["server"], server["port"])] = server
			except OSError as e:  # also that nobody answers any more
				printl(f"{kind}: {e}", self, "D")
		return list(found.values())

	def read(self, answer, host, kind):
		"""@return: None if it is no answer of such a server"""
		try:
			data = loads(answer)
			address = urlsplit(data.get("Address") or "")
			return {"kind": kind, "serverName": data.get("Name") or host, "server": host, "port": address.port or self.DEFAULT_PORT, "isSecure": address.scheme == "https"}
		except (AttributeError, ValueError):
			return None


mediaBrowserFinder = MediaBrowserFinder()
