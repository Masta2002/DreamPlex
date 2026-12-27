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
from http.server import BaseHTTPRequestHandler
from queue import SimpleQueue
from time import sleep
from urllib.parse import parse_qs, urlparse
from xml.sax.saxutils import escape

from Components.config import config

from . import _
from .DPH_Common import callOnMainLoop, getOKMsg, getPlexHeaders, getUUID, getVersion, getXMLHeader, printError, printl2 as printl


class RemoteHandler(BaseHTTPRequestHandler):
	"""What an app asks the receiver. Runs in a thread of its own for each request."""

	# these need nothing but their name
	COMMANDS = {f"player/playback/{x}": x for x in ("pause", "play", "stop", "skipNext", "skipPrevious", "stepForward", "stepBack")}
	NUMBERS = ("commandID", "volume", "offset")

	session = None
	playerCallback = None
	subMgr = None  # the one of the daemon
	protocol_version = 'HTTP/1.1'

	def do_HEAD(self):
		printl("Serving HEAD request...", self, "D")
		self.answer_request()

	def do_GET(self):
		printl("Serving GET request...", self, "D")
		self.answer_request()

	def do_OPTIONS(self):
		printl("Serving OPTIONS request...", self, "D")
		self.send_response(200)
		self.send_header('Content-Length', '0')
		self.send_header('Content-Type', 'text/plain')
		self.send_header('Connection', 'close')
		self.setAccessControlHeaders()
		self.end_headers()

	def response(self, body, headers=None, code=200):
		if isinstance(body, str):
			body = body.encode("utf-8")

		try:
			self.send_response(code)

			for key, value in (headers or {}).items():
				self.send_header(key, value)

			self.send_header('Content-Length', len(body))
			self.send_header('Connection', "close")

			self.setAccessControlHeaders()

			self.end_headers()
			self.wfile.write(body)
		except OSError as e:
			printl(f"the app is gone: {e}", self, "D")

	def answer_request(self):
		try:
			path = self.path[1:].partition("?")[0]
			printl(f"request path is: [{path}]", self, "D")

			params = self.getParams()
			if not self.areNumbers(params):
				self.response("", code=400)
				return

			uuid = self.headers.get("X-Plex-Client-Identifier") or self.client_address[0]
			commandID = params.get("commandID", 0)
			self.playerCallback({"command": "updateCommandId", "uuid": uuid, "commandID": commandID})

			if path == "resources":
				self.response(f"{getXMLHeader()}{self.getResourceXml()}", getPlexHeaders())

			elif path == "player/timeline/poll":
				if params.get("wait", "0") == "1":
					sleep(1)
				self.answerPoll(commandID)

			else:
				self.response(getOKMsg(), getPlexHeaders())

				if path == "player/timeline/subscribe":
					self.playerCallback({"command": "addSubscriber", "protocol": params.get("protocol"), "host": self.client_address[0], "port": params.get("port"), "uuid": uuid, "commandID": commandID})

				elif path == "player/timeline/unsubscribe":
					self.playerCallback({"command": "removeSubscriber", "uuid": uuid})

				elif path == "player/playback/setParameters":
					if "volume" in params:
						self.playerCallback({"command": "setVolume", "volume": params["volume"]})

				elif path in self.COMMANDS:
					self.playerCallback({"command": self.COMMANDS[path]})

				elif path == "player/playback/seekTo":
					self.playerCallback({"command": "seekTo", "offset": params["offset"]})

				elif path == "player/playback/setStreams":
					if params.get("type", "video") == "video":
						self.playerCallback({"command": "setStreams", "audioId": params.get("audioStreamID"), "subtitleId": params.get("subtitleStreamID")})

				elif path == "player/playback/skipTo":
					self.playerCallback({"command": "skipTo", "key": params.get("key"), "itemId": params.get("playQueueItemID")})

				elif path == "player/playback/playMedia":
					self.playMedia(params)
		except Exception as error:
			printError(error, self)

	def playMedia(self, params):
		"""The servers of the settings are asked for the title, the same one may be there twice, by address and by plex.tv."""
		machineIdentifier = params["machineIdentifier"]
		printl(f"target machineIdentifier: {machineIdentifier}", self, "D")

		data = None
		reason = _("The app has sent a title of a server that is not in the settings of DreamPlex.")
		for serverConfig in config.plugins.dreamplex.Entries:
			if data is None and serverConfig.serverKind.value == "plex" and machineIdentifier in serverConfig.machineIdentifier.value:
				data, reason = self.readTitle(serverConfig, params)

		if data is not None:
			self.playerCallback(data)
		else:
			self.playerCallback({"command": "showError", "message": reason})

	def readTitle(self, serverConfig, params):
		"""@return: command for the player or None, reason"""
		from .DP_PlexLibrary import PlexLibrary  # most of the time nobody sends a title

		key = params["key"]
		address = f"{params.get('address', self.client_address[0])}:{params['port']}"
		plexInstance = PlexLibrary(serverConfig, address, params["machineIdentifier"])
		plexInstance.signIn()
		plexTvError = plexInstance.lastError

		if serverConfig.connectionType.value == "2":
			start = f"{params.get('protocol', 'http')}://{address}"
		else:
			# the app may know the server by another address: the one of the settings has the token
			address = plexInstance.g_currentServer
			start = plexInstance.getContentUrl(address, "")

		listViewList, currentIndex = self.readQueue(plexInstance, start, params)
		isQueue = bool(listViewList)
		if not isQueue:
			listViewList = plexInstance.getMixedContentFromSection(f"{start}{key}", fromRemotePlayer=True)[0]
		if not listViewList:  # the player can not be opened with nothing to play
			printl("nothing to play ...", self, "W")
			return None, plexTvError or plexInstance.getLastErrorMessage()

		return {
			"command": "playMedia",
			"plexInstance": plexInstance,
			"currentKey": key,
			"listViewList": listViewList,
			"currentIndex": currentIndex,
			"libraryName": "Mixed",
			"autoPlayMode": isQueue,
			"resumeMode": False,  # the app has asked whether to resume
			"startOffset": int(float(params.get("offset", 0))),
			"playbackMode": serverConfig.playbackType.value,
			"subtitleData": plexInstance.getSelectedSubtitleDataById(address, key.split("/")[-1])
		}, None

	def readQueue(self, plexInstance, start, params):
		"""
		What the app wants to play one after the other, e.g. the next episodes.

		@return: titles and the position of the one to start with, [] and 0 without a queue
		"""
		path = params.get("containerKey", "")
		titles, position = [], None
		if path.startswith("/playQueues/"):
			titles, queue = plexInstance.getMixedContentFromSection(f"{start}{path}", fromRemotePlayer=True)
			itemId = params.get("playQueueItemID") or queue.get("playQueueSelectedItemID")
			matching = [x for x, title in enumerate(titles) if title[1].get("key") == params["key"]]
			position = next((x for x in matching if titles[x][1].get("playQueueItemID") == itemId), matching[0] if matching else None)
			for title in titles:
				title[1]["queue"] = {"containerKey": path, "playQueueID": queue.get("playQueueID", ""), "playQueueVersion": queue.get("playQueueVersion", ""), "playQueueItemID": title[1].get("playQueueItemID", "")}
		return ([], 0) if position is None else (titles, position)

	def areNumbers(self, params):
		"""These are used on the main loop, where nonsense would take enigma2 down."""
		try:
			for name in self.NUMBERS:
				if name in params:
					int(float(params[name]) if name == "offset" else params[name])
			isRight = True
		except (OverflowError, ValueError):
			printl(f"not a number: {params}", self, "W")
			isRight = False
		return isRight

	def log_message(self, format, *args):
		printl(format % args, self, "D")  # http.server writes to the log of enigma2

	def getTimeline(self):
		"""The player and its service may only be asked on the main loop."""
		answers = SimpleQueue()

		def ask():
			try:
				answers.put(self.subMgr.msg(self.getPlayers()))
			except Exception as e:  # the screen on top may change at any time
				printl(f"no state of the player: {e}", self, "W")
				answers.put(self.subMgr.msg({}))

		callOnMainLoop(ask)
		return answers.get(timeout=5)

	def answerPoll(self, commandID):
		self.response(self.getTimeline().replace("INSERTCOMMANDID", str(commandID)), {
			'Access-Control-Expose-Headers': 'X-Plex-Client-Identifier',
			'Content-Type': 'text/xml'
			})

	def address_string(self):
		return self.client_address[0]

	def getResourceXml(self):
		title = escape(config.plugins.dreamplex.boxName.value, {"'": "&apos;"})
		return f"<MediaContainer><Player protocolCapabilities='timeline,playback,playqueues' product='DreamPlex' version='{getVersion()}' platformVersion='{getVersion()}' platform='Enigma2' machineIdentifier='{getUUID()}' title='{title}' protocolVersion='1' deviceClass='stb'/></MediaContainer>"

	def setAccessControlHeaders(self):
		self.send_header('X-Plex-Client-Identifier', getUUID())
		self.send_header('Access-Control-Max-Age', '1209600')
		self.send_header('Access-Control-Allow-Credentials', 'true')
		self.send_header('Access-Control-Allow-Origin', '*')
		self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
		self.send_header("Access-Control-Allow-Headers", "accept,x-plex-client-identifier,x-plex-device,x-plex-device-name,x-plex-device-screen-resolution,x-plex-platform,x-plex-platform-version,x-plex-product,x-plex-target-client-identifier,x-plex-username,x-plex-version")

	def getParams(self):
		return {key: values[0] for key, values in parse_qs(urlparse(self.path).query).items()}

	def getPlayers(self):
		player = self.subMgr.findPlayer(self.session)
		return (player.getPlayer() or {}) if player is not None else {}
