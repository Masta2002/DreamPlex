# -*- coding: utf-8 -*-
"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

special thx to hippojay for his great work in plexbmc
which was the the base for this lib :-)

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
#===============================================================================
# IMPORT
#===============================================================================
import os
import ssl
import socket
import sys
import traceback
# import uuid
import pickle

from http.client import HTTPConnection, HTTPSConnection
from os.path import isfile, join
from unicodedata import normalize
from urllib.parse import quote_plus, unquote, urljoin
from urllib.request import urlopen, Request

from base64 import b64encode
from threading import Lock
from Components.config import config
from random import seed
from Tools.Directories import fileExists, copyfile

from Screens.Screen import Screen

from .__plugin__ import getPlugin, Plugin
from .__common__ import printl2 as printl, getXmlContent, getPlexHeader, encodeThat, getUUID, newPlaybackId, revokeCacheFiles, boxSupportsHdr, callOnMainLoop, getSslContext
from . import _  # _ is translation
from .DP_Config import defaultPluginFolderPath

from xml.etree import ElementTree as etree

#===============================================================================
#
#===============================================================================
#The method seed() sets the integer starting value used in generating random numbers. Call this function before calling any other random module function.
seed()

#===============================================================================
#
#===============================================================================
DEFAULT_PORT = "32400"
PLEXTV_SERVER = "plex.tv"
SOUND_TO_CONVERT = ("dca", "dca-ma", "dts", "truehd", "mlp")
SOUND_ONLY_PROFILE = "add-transcode-target(type=videoProfile&context=streaming&protocol=hls&container=mpegts&videoCodec=h264,hevc,mpeg2video&audioCodec=ac3,eac3,aac&replace=true)"
CONNECT_TIMEOUT = 15
ANSWER_TIMEOUT = 60  # a server that wakes its disks up, or a big library

#===============================================================================
#
#===============================================================================


def videoRangeOfPart(part):
	"""HDR kind of one version, read from its video stream: "DV", "HDR10",
	"HLG", or "" for SDR.

	Plex puts no range on <Media>: it tells by the video stream's transfer
	characteristic (colorTrc) and its Dolby Vision flag (DOVIPresent).
	"""
	streams = part.iter('Stream')
	for stream in streams:
		if stream.get('streamType') != "1":
			continue
		if stream.get('DOVIPresent') in ("1", "true"):
			return "DV"
		transfer = (stream.get('colorTrc') or "").lower()
		if transfer == "smpte2084":
			return "HDR10"
		if transfer == "arib-std-b67":
			return "HLG"
		return ""
	return ""

#===============================================================================
# PlexLibrary
#===============================================================================


class PlexLibrary(Screen):

	g_sessionID = None
	# one X-Plex-Session-Identifier per playback: this is what lets the
	# server tie the stream and the timeline reports together and show the
	# box in its "now playing" dashboard. Without it the reports still move
	# the resume point, but no session ever appears.
	g_playSessionID = None
	g_sections = []
	serverConfig_Name = "Plexserver"
	g_host = "192.168.45.190"
	serverConfig_port = "32400"
	g_currentServer = None
	serverConfig_connectionType = None
	g_showForeign = True
	g_address = None  # is later the combination of g_host : serverConfig_port
	serverConfig_playbackType = None
	g_stream = "0"  # 0 = linux local mount override, 1 = Selecting stream, 2 = smb/unc override 3 = transcode!?!?!
	g_useFilterSections = "true"  # show filter for media
	g_streamControl = "1"  # 1 unknown, 2 = unknown, 3 = All subs disabled
	g_channelview = "false"  # unknown
	g_flattenShow = False  # False = show seasons, True = show all
	g_playtheme = "false"
	g_forcedvd = "false"
	g_skipmetadata = "false"  # best understanding when looking getMoviesfromsection
	g_skipmediaflags = "false"  # best understanding when looking getMoviesfromsection
	g_skipimages = "false"
	g_loc = defaultPluginFolderPath[:-1]  # homeverzeichnis
	g_myplex_username = ""
	g_myplex_password = ""
	serverConfig_myplexToken = ""
	serverConfig_accessToken = ""
	g_myplex_accessToken = ""
	g_accessTokenDictHeader = ""
	g_accessTokenUrlHeader = ""
	g_transcode = "true"
	g_wolon = "true"
	g_wakeserver = "00-11-32-12-C5-F9"
	g_woldelay = 10
	g_nasoverride = "false"
	g_nasoverrideip = "192.168.45.190"
	g_nasuserid = "username"
	g_naspass = "password"
	g_nasroot = "Video"
	g_bonjour = "0"  # 0 = OFF, 1= ON
	serverConfig_quality = None
	g_capability = ""
	g_audioOutput = "2"  # 0 = "mp3,aac", 1 = "mp3,aac,ac3", 2 ="mp3,aac,ac3,dts"
	g_session = None
	g_serverConfig = None
	g_error = False
	g_showUnSeenCounts = False

	##################

	##################
	g_serverDict = []
	g_serverVersion = None
	g_myplex_accessTokenDict = {}
	g_sectionCache = None
	g_multiUser = False  # this is only true if we use plex.tv Connection and we have a plexPlass Account active on the server
	seenPic = "seen-fs8.png"
	unseenPic = "unseen-fs8.png"
	startedPic = "started-fs8.png"
	authHeader = None
	lastHeaderForServer = None
	lastResponse = None
	lastError = None
	# there is a plex.tv account and no token yet, see signIn()
	needsSignIn = False
	# the requests to the server go with the token of the account
	headerIsOfAccount = False
	fallback = ""
	http = "http"

	g_setSubtitleById_None = False  # mh
	g_SelectedEmbeddedSubtitleData = None  # mh

	#===========================================================================
	#
	#===========================================================================

	def __init__(self, session, serverConfig=None, resolvedMyPlexAddress=None, machineIdentifier=None):
		printl("", self, "S")

		Screen.__init__(self, session)

		self.g_error = False
		self.signInLock = Lock()
		printl(f"running on {sys.version_info}", self, "I")

		# per-address cache of section uuid -> numeric section id
		self.g_sectionKeyMaps = {}

		# from the same answer: section uuid -> what its server stamps it with
		self.g_sectionStamps = {}

		# version (mediaIndex) chosen in the playback dialog, consumed by
		# transcode() so the universal transcoder serves the right file
		self.g_selectedMediaIndex = None

		# global serverConfig
		self.g_serverConfig = serverConfig

		# global settings
		self.g_useFilterSections = config.plugins.dreamplex.showFilter.value
		self.g_showUnSeenCounts = config.plugins.dreamplex.showUnSeenCounts.value
		self.g_sessionID = getUUID()

		# server settings
		self.serverConfig_Name = str(self.g_serverConfig.name.value)
		self.serverConfig_connectionType = str(self.g_serverConfig.connectionType.value)
		self.http = "https" if self.g_serverConfig.secureConnection.value else "http"
		self.serverConfig_port = str(self.g_serverConfig.port.value)
		self.serverConfig_quality = str(self.g_serverConfig.quality.value)
		self.serverConfig_myplexToken = str(self.g_serverConfig.myplexToken.value)
		self.serverConfig_myplexLocalToken = str(self.g_serverConfig.myplexLocalToken.value)
		self.serverConfig_playbackType = self.g_serverConfig.playbackType.value
		self.serverConfig_localAuth = self.g_serverConfig.localAuth.value

		# manual token; getattr keeps configs saved by older versions working
		accessTokenConfig = getattr(self.g_serverConfig, "accessToken", None)
		if accessTokenConfig is not None:
			self.serverConfig_accessToken = str(accessTokenConfig.value).strip()
		else:
			self.serverConfig_accessToken = ""

		# PLAYBACK TYPES
		self.g_segments = self.g_serverConfig.segments.value  # is needed here because of fallback

		self.setPlaybackType(self.serverConfig_playbackType)

		printl(f"using this debugMode: {config.plugins.dreamplex.debugMode.value}", self, "D")
		printl(f"using this serverName: {self.serverConfig_Name}", self, "I")
		printl(f"using this connectionType: {self.serverConfig_connectionType}", self, "I")

		# CONNECTIONS TYPES
		if self.serverConfig_connectionType == "2":  # plex.tv
			self.setMyPlexData()

		elif self.serverConfig_connectionType == "0":  # IP
			self.setIpData()

			if self.serverConfig_localAuth:
				self.setMyPlexData()

		else:  # DNS
			try:
				self.g_host = str(socket.gethostbyname(self.g_serverConfig.dns.value))
				printl(f"using this FQDN: {self.g_serverConfig.dns.value}", self, "I")
				printl(f"found this ip for fqdn: {self.g_host}", self, "I")
				printl(f"using this serverPort: {self.serverConfig_port}", self, "I")
			except Exception as e:
				printl(f"socket error: {e}", self, "W")
				printl("trying fallback to ip", self, "I")
				self.g_host = "%d.%d.%d.%d" % tuple(self.g_serverConfig.ip.value)

		# if self.g_error is True:
		# 	self.leaveOnError()
		# else:
		#Fill serverdata to global g_serverDict
		self.prepareServerDict(resolvedMyPlexAddress, machineIdentifier)

		printl("", self, "C")

	#============================================================================
	#
	#============================================================================
	def setPlaybackType(self, myType):
		if myType == "0":  # STREAMED
			self.g_stream = "1"
			self.g_transcode = "false"

		elif myType == "1":  # TRANSCODED
			self.g_stream = "1"
			self.g_transcode = "true"
			self.g_segments = self.g_serverConfig.segments.value

			printl(f"using transcode: {self.g_transcode}", self, "I")
			printl(f"using this transcoding quality: {self.serverConfig_quality}", self, "I")
			printl(f"using this segments size: {self.g_segments}", self, "I")

		elif myType == "2":  # DIRECT LOCAL
			self.g_stream = "0"
			self.g_transcode = "false"

		else:
			# not a mode: "default", from a caller that never chose one. That
			# is the mode this server is configured with - not the one the
			# previous title left behind in this shared object, and not a
			# silent drop to streamed for a server set to transcoded
			configured = str(self.serverConfig_playbackType)
			if configured in ("0", "1", "2"):
				self.setPlaybackType(configured)

		# elif myType == "3": # DIRECT REMOTE
		# 	self.g_stream = "2"
		# 	self.g_transcode = "false"
		# 	self.g_nasoverride = "true"
		# 	self.g_nasoverrideip = "%d.%d.%d.%d" % tuple(self.g_serverConfig.nasOverrideIp.value)
		# 	self.g_nasuserid = str(self.g_serverConfig.smbUser.value)
		# 	self.g_naspass = str(self.g_serverConfig.smbPassword.value)
		# 	self.g_nasroot = str(self.g_serverConfig.nasRoot.value)
#===============================================================================
# LIBRARY ACCESS
#===============================================================================
	#===========================================================================
	#
	#===========================================================================
	def getSectionTypes(self):
		printl("", self, "S")

		fullList = []
		entryData = {}
		fullList.append((_("Movies"), Plugin.MENU_MOVIES, "movieEntry", entryData))
		fullList.append((_("Tv Shows"), Plugin.MENU_TVSHOWS, "showEntry", entryData))
		fullList.append((_("Music"), Plugin.MENU_MUSIC, "musicEntry", entryData))

		extend = False  # SWITCH

		if extend:
			fullList.append((_("Pictures"), Plugin.MENU_PICTURES, "pictureEntry", entryData))
			fullList.append((_("Channels"), Plugin.MENU_CHANNELS, "channelEntry", entryData))

		printl(f"mainMenuList: {fullList}", self, "D")
		printl("", self, "C")
		return fullList

	def getServerSectionPaths(self):
		sectionpaths = []

		if self.serverConfig_connectionType == "2":
			return []

		# sections tree
		tree = self.getAllSectionsXmlTree()
		if not tree:
			printl("getAllSectionsXmlTree: none", self, "D")
			return []

		entries = tree.findall('Directory')
		for entry in entries:
			# get paths
			spaths = entry.findall('Location')
			for spath in spaths:
				spathitems = dict(spath.items())
				if "path" in spathitems:
					pathvalue = spathitems['path']
					if pathvalue:
						if pathvalue[-1] != '/':
							pathvalue = f"{pathvalue}/"
						if pathvalue not in sectionpaths:
							sectionpaths.append(pathvalue)

		printl(f"getServerSectionPaths_All: {sectionpaths}", None, "D")

		_sectionpathsA = []
		_sectionpathsB = []

		for sectionpath in sectionpaths:
			_sectionpath = sectionpath[:-1]
			head, tail = os.path.split(_sectionpath)
			_sectionpathsA.append(head)

		_sectionpathsA_dict = {i: _sectionpathsA.count(i) for i in _sectionpathsA}
		for s, c in _sectionpathsA_dict.items():
			if c > 1:
				_sectionpathsB.append(s)

		_sectionpathsA = []
		_sectionpathsC = []

		for sectionpath in sectionpaths:
			found = False
			for sectionpathb in _sectionpathsB:
				if sectionpathb in sectionpath:
					found = True
					if sectionpathb not in _sectionpathsC:
						_sectionpathsC.append(sectionpathb)

			if not found:
				_sectionpathsA.append(sectionpath)

		sectionpaths = _sectionpathsC + _sectionpathsA
		_sectionpathsA = []
		for sectionpath in sectionpaths:
			if sectionpath[-1] != '/':
				sectionpath = f"{sectionpath}/"
			_sectionpathsA.append(sectionpath)

		sectionpaths = sorted(_sectionpathsA)

		printl(f"getServerSectionPaths_Filter: {sectionpaths}", None, "D")
		return sectionpaths

	#============================================================================
	#
	#============================================================================

	def getAllSections(self, myFilter=None, serverFilterActive=False):
		printl("getAllSections", self, "S")
		printl(f"myFilter: {myFilter}", self, "D")

		fullList = []
		serverList = []
		sharedServersCount = []
		entryData = None

		self.sectionCacheLoaded = False
		self.changedSections = []
		if config.plugins.dreamplex.useCache.value:
			# load section cache
			self.loadSectionCache()

			# with plex.tv the stamps of a section are those of its server, and
			# they come in a list that is kept: it is asked for again each
			# time, as the list of a server that is asked directly is
			self.g_sectionKeyMaps = {}
			self.g_sectionStamps = {}

		# an error of an earlier request is not the reason if this one has none
		self.lastError = None

		# sections tree
		tree = self.getAllSectionsXmlTree()

		if not tree:
			# an empty list, not the ([], {}) of the view loaders: the server menu
			# took that pair for a list of two rows, the first one an empty list,
			# and the listbox took enigma2 down with it (seen on OpenATV 7.6.0)
			printl("", self, "C")
			return []
		else:
			entries = tree.findall('Directory')
			counter = 0

			printl(f"entries: {entries}", self, "D")

			summerizeServers = config.plugins.dreamplex.summerizeServers.value

			if summerizeServers and not serverFilterActive and self.serverConfig_connectionType == "2":

				for entry in entries:
					counter += 1
					entryData = (dict(entry.items()))

					# first we check if there are more servers over sharing involed
					if self.serverConfig_connectionType == "2":
						if "serverName" in entryData:
							if str(entryData['serverName']) not in sharedServersCount:
								sharedServersCount.append(str(entryData['serverName']))

								if "sourceTitle" in entryData:
									serverName = str(entryData['sourceTitle'])
								else:
									serverName = str(entryData['serverName'])
								entryData["myCurrentFilterData"] = myFilter
								serverList.append((serverName, Plugin.MENU_SERVERFILTER, "serverFilter", entryData))

				return serverList

			else:
				for entry in entries:
					counter += 1
					entryData = (dict(entry.items()))

					# first we check if there are more servers over sharing involed
					if self.serverConfig_connectionType == "2":
						if "serverName" in entryData:
							if str(entryData['serverName']) not in sharedServersCount:
								sharedServersCount.append(str(entryData['serverName']))

					if summerizeServers and serverFilterActive:
						if str(entryData['serverName']) != serverFilterActive:
							continue

					# add specific data to entryData if needed
					if self.serverConfig_connectionType == "2":  # plex.tv
						entryData["address"] = f"{entryData['address']}:{entryData['port']}"

						# we have to do this because via plex.tv there could be diffrent servers with other tokens
						if str(entryData.get('address')) not in self.g_myplex_accessToken:
							printl(f"section address{entryData.get('address')}", self, "D")
							#self.g_myplex_accessTokenDict[str(entryData.get('address'))] = str(entryData.get('accessToken', None))

						# finally we set AccessTokenHeader
						self.setAccessTokenHeader(address=str(entryData.get('address')), accessToken=str(entryData.get('accessToken', None)), serverVersion=str(entryData.get('serverVersion')))

						# modern plex.tv announces 'path'/'key' as a bare
						# per-share hash the PMS itself does not accept;
						# resolve it to the server's numeric section id
						entryData["path"] = self.resolveSectionPath(entryData)
					else:
						entryData["path"] = f"/library/sections/{entryData.get('key')}"
						entryData["address"] = str(f"{self.g_host}:{self.serverConfig_port}")

					# set the source for the section data: below the lines above,
					# with plex.tv the stamps are asked of the server of the
					# section, and that takes its address and its token
					source = "plex"
					if config.plugins.dreamplex.useCache.value:
						source = self.updateSectionCache(entryData)

					entryData["source"] = source

					if not self.g_useFilterSections and entryData.get('type') != 'artist':
						entryData["path"] += '/all'

					#entryData["serverName"] = self.serverConfig_Name.encode()
					entryData["contentUrl"] = self.getContentUrl(entryData['address'], entryData['path'])  # former t_url

					# marker for getSectionFilter: modern PMS answer /library/sections/<id>
					# without Directory children, so the filter menu must be synthesized
					entryData["isSectionRoot"] = True

					# if this is a plex.tv connection we look if we should provide more information for better overview since plex.tv combines all servers and shares
					detail = ""
					if config.plugins.dreamplex.showDetailsInList.value and self.serverConfig_connectionType == "2":
						if config.plugins.dreamplex.showDetailsInListDetailType.value == "1":
							if "sourceTitle" in entryData:
								detail = f" \n( {entryData['sourceTitle']})"
							else:
								detail = f" \n({entryData['serverName']})"
						elif config.plugins.dreamplex.showDetailsInListDetailType.value == "2":
							if "serverName" in entryData:
								detail = f" \n({entryData['serverName']})"

					title = entryData.get('title')
					title = title
					entryName = _(title) + detail

					if entryData.get('type') == 'show':
						printl("_MODE_TVSHOWS detected", self, "D")
						if myFilter is not None and myFilter != "tvshow":
							continue

						if self.g_useFilterSections:
							fullList.append((entryName, Plugin.MENU_FILTER, "showEntry", entryData))
						else:
							fullList.append((_(title), getPlugin("tvshows", Plugin.MENU_TVSHOWS), "showEntry", entryData))

					elif entryData.get('type') == 'movie':
						printl("_MODE_MOVIES detected", self, "D")
						if (myFilter is not None) and (myFilter != "movies"):
							continue

						if self.g_useFilterSections:
							fullList.append((entryName, Plugin.MENU_FILTER, "movieEntry", entryData))
						else:
							fullList.append((_(title), getPlugin("movies", Plugin.MENU_MOVIES), "movieEntry", entryData))

					elif entryData.get('type') == 'artist':
						printl("_MODE_ARTISTS detected", self, "D")
						if (myFilter is not None) and (myFilter != "music"):
							continue

						# in case of music we use always filters
						fullList.append((entryName, Plugin.MENU_FILTER, "musicEntry", entryData))

					elif entryData.get('type') == 'photo':
						if myFilter is None:
							entryData["contentUrl"] = self.getContentUrl(entryData["address"], f"{entryData['path'].removesuffix('/all')}/all")
							fullList.append((entryName, getPlugin("pictures", Plugin.MENU_PICTURES), "pictureEntry", entryData))

					else:
						raise Exception("we should not be here")

			# now the tokenDict should be filled
			printl(f"g_myplex_accessTokenDict: {self.g_myplex_accessTokenDict}", self, "D")

			if len(sharedServersCount) <= 1:
				if entryData is not None:
					onDeck = dict()
					onDeck["contentUrl"] = self.getContentUrl(entryData['address'], "/library/onDeck")
					onDeck["type"] = "movie"
					onDeck["currentViewMode"] = "movie"
					onDeck["nextViewMode"] = "mixed"
					#mh //fullList.append((_("onDeck"), getPlugin("mixed", Plugin.MENU_MIXED), "mixedEntry", onDeck))
					fullList.insert(0, (_("On Deck"), getPlugin("mixed", Plugin.MENU_MIXED), "mixedEntry", onDeck))

					recentlyAdded = dict()
					recentlyAdded["contentUrl"] = self.getContentUrl(entryData['address'], "/library/recentlyAdded")
					recentlyAdded["type"] = "movie"
					recentlyAdded["currentViewMode"] = "movie"
					recentlyAdded["nextViewMode"] = "mixed"
					#mh //fullList.append((_("New"), getPlugin("mixed", Plugin.MENU_MIXED), "mixedEntry", recentlyAdded))
					fullList.insert(1, (_("New"), getPlugin("mixed", Plugin.MENU_MIXED), "mixedEntry", recentlyAdded))

					if myFilter is None:
						playlists = {"type": "playlist", "contentUrl": self.getContentUrl(entryData["address"], "/playlists")}
						fullList.append((_("Playlists"), Plugin.MENU_FILTER, "showFilter", playlists))

					if config.plugins.dreamplex.useCache.value:
						self.saveSectionCache()

			# as a last step we check if there where any content
			if counter == 0:
				self.lastError = _("No data in this section!")

		printl("", self, "C")
		return fullList

	#=============================================================================
	#
	#=============================================================================
	def loadSectionsOfServer(self, address):
		"""
		The server's own /library/sections: the numeric id of each section and
		what the server stamps it with, by uuid. One request per server; a
		server that does not answer leaves both empty.
		"""
		printl("", self, "S")

		if address not in self.g_sectionKeyMaps:
			mapping = {}
			stamps = {}
			tree = self.getXmlTreeFromUrl(f"{self.http}://{address}/library/sections")
			if tree is not None:
				for directory in tree.findall("Directory"):
					uuid = directory.get("uuid")
					key = directory.get("key")
					if uuid and key:
						mapping[uuid] = key
					if uuid:
						stamps[uuid] = self.getStampsOfSection(directory)
			self.g_sectionKeyMaps[address] = mapping
			self.g_sectionStamps[address] = stamps
			printl(f"section key map for {address}: {mapping}", self, "D")

		printl("", self, "C")

	#=============================================================================
	#
	#=============================================================================
	def resolveSectionPath(self, entryData):
		"""
		Old plex.tv answers carried path="/library/sections/<numeric id>".
		Modern ones only ship a bare per-share hash (e.g. "21b946...") in
		'path'/'key', which the PMS itself answers with 404. Resolve the
		numeric id by matching the section uuid against the server's own
		/library/sections listing (one request per server, cached).
		"""
		printl("", self, "S")

		path = str(entryData.get("path", ""))
		if path.startswith("/"):
			# legacy plex.tv format, nothing to resolve
			printl("", self, "C")
			return path

		address = str(entryData["address"])
		self.loadSectionsOfServer(address)

		numericKey = self.g_sectionKeyMaps[address].get(entryData.get("uuid"))

		if numericKey:
			entryData["key"] = numericKey
			printl(f"resolved section '{entryData.get('title')}' to numeric key {numericKey}", self, "D")
			printl("", self, "C")
			return f"/library/sections/{numericKey}"

		# last resort: prefix whatever key we have so the URL is well-formed
		fallbackKey = str(entryData.get("key") or path or "0")
		printl(f"no numeric key for section uuid {entryData.get('uuid')}, using {fallbackKey}", self, "W")
		printl("", self, "C")
		return f"/library/sections/{fallbackKey}"

	#=============================================================================
	#
	#=============================================================================
	def getSectionFilter(self, incomingEntryData):
		printl("", self, "S")
		printl(f"incomingEntryData: {incomingEntryData}", self, "D")

		# we need this for cache mechanism
		if "uuid" in incomingEntryData:
			printl("we have a uuid ...", self, "D")
			self.currentUuid = incomingEntryData["uuid"]

		if "type" in incomingEntryData:
			printl("we have a type ...", self, "D")
			self.type = incomingEntryData["type"]

		if incomingEntryData.get("localMenu"):
			return self.getSynthesizedSectionFilter(incomingEntryData)

		if incomingEntryData.get("type") == "playlist":
			return self.getPlaylists(incomingEntryData["contentUrl"])

		fullList = []
		# get xml from url
		tree = self.getXmlTreeFromUrl(incomingEntryData["contentUrl"])

		# no Element truthiness here: a childless container must reach the
		# synthesizer below, and Element.__bool__ is deprecated anyway
		if tree is not None:
			entries = tree.findall('Directory')
		else:
			entries = []
		counter = 0

		for entry in entries:
			counter += 1
			entryData = (dict(entry.items()))

			entryData["hasSecondaryTag"] = entryData.get("secondary", False)
			entryData["hasPromptTag"] = entryData.get("prompt", False)
			entryData["type"] = incomingEntryData["type"]

			title = entryData.get('title')
			title = title

			# the server names the "all" filter after the section on movie
			# libraries (e.g. "All Pel·lis"), so it never matches a catalogue
			# entry and shows untranslated; on show/artist libraries it is the
			# generic "All Shows"/"All Artists" which the catalogue does cover.
			# Use the same translatable label the synthesized menu uses, so
			# "Todos" is consistent regardless of section name or server.
			if entryData.get("key") == "all":
				sectionType = incomingEntryData.get("type")
				if sectionType in ("show", "episode"):
					label = _("All Shows")
				elif sectionType == "artist":
					label = _("All Artists")
				else:
					label = _("All Movies")
			else:
				label = _(title)

			# modern PMS ships the ready-to-use content path of a filter value
			# (e.g. /library/sections/1/all?genre=123) in the fastKey attribute;
			# the legacy contentUrl + "/" + key drill-in no longer exists there
			fastKey = entryData.get("fastKey")
			if fastKey:
				server = self.getServerFromURL(incomingEntryData["contentUrl"])
				entryData["contentUrl"] = f"{self.http}://{server}{fastKey}"
			elif str(entryData.get("key", "")).startswith("/"):  # a collection
				entryData["contentUrl"] = f"{self.http}://{self.getServerFromURL(incomingEntryData['contentUrl'])}{entryData['key']}"
			else:
				entryData["contentUrl"] = f"{incomingEntryData['contentUrl']}/{entryData['key']}"

			if entryData["hasSecondaryTag"]:  # means that the next answer is a filter
				fullList.append((label, Plugin.MENU_FILTER, "showFilter", entryData))

			else:
				if config.plugins.dreamplex.useCache.value:
					# we set this here now to have this information later
					if self.currentUuid in self.g_sectionCache:
						entryData["source"] = self.g_sectionCache[self.currentUuid]["source"]
					else:
						entryData["source"] = "plex"

					entryData["uuid"] = self.currentUuid
					entryData["type"] = self.type

				if incomingEntryData["type"] == 'show' or incomingEntryData["type"] == 'episode':
					fullList.append((label, getPlugin("tvshows", Plugin.MENU_TVSHOWS), "showEntry", entryData))

				elif incomingEntryData["type"] == 'movie':
					fullList.append((label, getPlugin("movies", Plugin.MENU_MOVIES), "movieEntry", entryData))

				elif incomingEntryData["type"] == 'artist':
					fullList.append((label, getPlugin("music", Plugin.MENU_MUSIC), "musicEntry", entryData))

				# elif incomingEntryData["type"] == 'photo':
				# 	printl( "_MODE_PHOTOS detected", self, "D")

				else:
					raise Exception("we should not be here")

			printl(f"entryData: {entryData}", self, "D")

		# modern PMS answers the section root without Directory children:
		# build the menu locally instead of failing with "No data"
		if counter == 0:
			if incomingEntryData.get("isSectionRoot", False) and tree is not None and tree.tag == "MediaContainer":
				printl("no filter children from PMS, synthesizing section menu", self, "I")
				fullList = self.getSynthesizedSectionFilter(incomingEntryData)

			if not fullList:
				self.lastError = _("No data in this section!")

		printl("", self, "C")
		return fullList

	#=============================================================================
	#
	#=============================================================================
	def getSynthesizedSectionFilter(self, incomingEntryData):
		"""
		Modern Plex Media Servers no longer answer /library/sections/<id>
		with the legacy secondary navigation (All/Unwatched/By Genre/...).
		Build that menu locally with the same tuple shapes getSectionFilter()
		produces, so DP_ServerMenu/DP_LibMain need no changes at all.
		"""
		printl("", self, "S")

		sectionType = incomingEntryData.get("type")
		rootUrl = incomingEntryData["contentUrl"]

		# (title, key, kind, extraData)
		# kind: None = content entry, "secondary" = next level is a filter
		# list, "prompt" = ask for a search string first
		if sectionType == 'movie':
			plugin = getPlugin("movies", Plugin.MENU_MOVIES)
			entryType = "movieEntry"
			menu = [
				(_("All Movies"), "all", None, None),
				(_("Unwatched"), "all?unwatched=1", None, None),
				(_("Recently Added"), "recentlyAdded", None, None),
				(_("Recently Released"), "newest", None, None),
				(_("On Deck"), "onDeck", None, None),
				(_("Collections"), "collections", "secondary", None),
				(_("By Genre"), "genre", "secondary", None),
				(_("By Year"), "year", "secondary", None),
				(_("By Decade"), "decade", "secondary", None),
				(_("More filters..."), "moreFilters", "menu", None),
				(_("Sorted by..."), "sortedBy", "menu", None),
				(_("Search..."), "search?type=1", "prompt", None),
			]

		elif sectionType == 'show' or sectionType == 'episode':
			plugin = getPlugin("tvshows", Plugin.MENU_TVSHOWS)
			entryType = "showEntry"
			# recentlyAdded/onDeck answer episodes and seasons mixed together;
			# DP_LibShows switches to the direct Video+Directory parser for
			# exactly these key values
			menu = [
				(_("All Shows"), "all", None, None),
				(_("Unwatched"), "all?unwatched=1", None, None),
				(_("Recently Added"), "recentlyAdded", None, None),
				(_("On Deck"), "onDeck", None, None),
				(_("Collections"), "collections", "secondary", None),
				(_("By Genre"), "genre", "secondary", None),
				(_("By Year"), "year", "secondary", None),
				(_("More filters..."), "moreFilters", "menu", None),
				(_("Sorted by..."), "sortedBy", "menu", None),
				(_("Search..."), "search?type=2", "prompt", None),
			]

		elif sectionType == 'artist':
			plugin = getPlugin("music", Plugin.MENU_MUSIC)
			entryType = "musicEntry"
			# recently added music answers albums, route it to the album parser
			menu = [
				(_("All Artists"), "all", None, None),
				(_("Recently Added"), "recentlyAdded", None,
					{"nextViewMode": "ShowAlbums", "currentViewMode": "ShowAlbums"}),
				(_("By Genre"), "genre", "secondary", None),
				(_("Search..."), "search?type=8", "prompt", None),
			]

		else:
			printl(f"unsupported section type: {sectionType}", self, "W")
			printl("", self, "C")
			return []

		if incomingEntryData.get("localMenu"):
			menu = self.getLocalMenu(incomingEntryData["localMenu"], sectionType)

		fullList = []
		for title, key, kind, extraData in menu:
			entryData = {
				"title": title,
				"key": key,
				"type": sectionType,
				"contentUrl": f"{rootUrl}/{key}",
				"hasSecondaryTag": kind in ("secondary", "menu"),
				"hasPromptTag": kind == "prompt",
				"synthesized": True,
			}

			if extraData:
				entryData.update(extraData)

			if kind == "menu":  # built here, the server is not asked
				entryData.update({"contentUrl": rootUrl, "localMenu": key})

			if kind in ("secondary", "menu"):
				fullList.append((title, Plugin.MENU_FILTER, "showFilter", entryData))
			else:
				if config.plugins.dreamplex.useCache.value:
					currentUuid = getattr(self, "currentUuid", None)
					if currentUuid in self.g_sectionCache:
						entryData["source"] = self.g_sectionCache[currentUuid]["source"]
					else:
						entryData["source"] = "plex"

					entryData["uuid"] = currentUuid

				fullList.append((title, plugin, entryType, entryData))

			printl(f"synthesized entryData: {entryData}", self, "D")

		printl("", self, "C")
		return fullList

	#===========================================================================
	#
	#===========================================================================
	def getLocalMenu(self, name, sectionType):
		"""The second page of the menu of a section, in the form of the first one."""
		if name == "sortedBy":
			menu = [
				(_("Recently watched"), "all?sort=lastViewedAt:desc", None, None),
				(_("Rating"), "all?sort=rating:desc", None, None),
				(_("Date of release, newest first"), "all?sort=originallyAvailableAt:desc", None, None),
				(_("Date of release, oldest first"), "all?sort=originallyAvailableAt:asc", None, None),
				(_("Date added"), "all?sort=addedAt:desc", None, None),
				(_("Random"), "all?sort=random", None, None),
			]
			if sectionType == "movie":
				menu.insert(4, (_("Duration"), "all?sort=duration:asc", None, None))
		else:
			menu = [
				(_("By Actor"), "actor", "secondary", None),
				(_("By Age Rating"), "contentRating", "secondary", None),
				(_("By Studio"), "studio", "secondary", None),
			]
			if sectionType == "movie":
				menu[1:1] = [(_("By Director"), "director", "secondary", None), (_("By Country"), "country", "secondary", None)]
				menu.append((_("By Resolution"), "resolution", "secondary", None))
				menu.append((_("Partly watched"), "all?inProgress=1", None, None))
		return menu

	#===========================================================================
	#
	#===========================================================================
	def getPlaylists(self, contentUrl):
		"""Playlists of all libraries, each opens as a mixed list or as tracks."""
		server = self.getServerFromURL(contentUrl)
		fullList = []
		for entry in self.getXmlTreeFromUrl(contentUrl).findall("Playlist"):
			entryData = dict(entry.items())
			isMusic = entryData.get("playlistType") == "audio"
			entryData.update({
				"contentUrl": f"{self.http}://{server}{entryData['key']}",
				"type": "artist" if isMusic else "movie",
				"key": "playlist",
				"nextViewMode": "ShowTracks" if isMusic else "mixed",
				"currentViewMode": "ShowTracks" if isMusic else "movie",
			})
			plugin = getPlugin("music", Plugin.MENU_MUSIC) if isMusic else getPlugin("mixed", Plugin.MENU_MIXED)
			fullList.append((entryData["title"], plugin, "musicEntry" if isMusic else "mixedEntry", entryData))
		if not fullList:
			self.lastError = self.lastError or _("There is no playlist on this server.")
		return fullList

	#===========================================================================
	#
	#===========================================================================
	def getMoviesFromSection(self, url):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		printl("", self, "C")
		return self.getMediaData(url, tagType="Video", nextViewMode="play", currentViewMode="ShowMovies")

	#===========================================================================
	#
	#===========================================================================
	def getMixedContentFromSection(self, url, fromRemotePlayer=False, limit=None):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		printl("", self, "C")
		return self.getMediaData(url, tagType="Video", nextViewMode="play", currentViewMode="ShowMovies", fromRemotePlayer=fromRemotePlayer, limit=limit)

	#===============================================================================
	#
	#===============================================================================
	def getMusicByArtist(self, url):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		printl("", self, "C")
		return self.getDirectoryData(url, nextViewMode="ShowAlbums", currentViewMode="ShowArtists")

	#===============================================================================
	#
	#===============================================================================
	def getMusicByAlbum(self, url):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		printl("", self, "C")
		return self.getMediaData(url, tagType="Track", nextViewMode="ShowTracks", currentViewMode="ShowAlbums")

	#===========================================================================
	#
	#===========================================================================
	def getMusicTracks(self, url):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		printl("", self, "C")
		return self.getMediaData(url, tagType="Track", nextViewMode="play", currentViewMode="ShowTracks")

	#=======================================================================
	#
	#=======================================================================
	def getShowsFromSection(self, url):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		fullList = []

		# get xml from url
		tree = self.getXmlTreeFromUrlPaged(url)
		server = str(self.getServerFromURL(url))
		# find coressponding tags in xml

		if not tree:
			return [], {}
		else:
			entries = tree.findall('Directory')

			# write global xml data to entryData
			mediaContainer = (dict(tree.items()))
			printl(f"mediaContainer: {mediaContainer}", self, "D")

			for entry in entries:
				entryData = (dict(entry.items()))
				printl(f"entryData: {entryData}", self, "D")

				entryData["currentViewMode"] = "ShowShows"
				entryData["nextViewMode"] = "ShowSeasons"
				entryData['server'] = server
				entryData['tagType'] = "Show"

				if "type" not in entryData:
					entryData["type"] = "show"

				entryData['genre'] = " / ".join(self.getListFromTag(entry, "Genre"))

				# now we populate entryData with the transcode data for images
				entryData = self.getImageData(entryData, entry, server)

				entryData['token'] = self.g_myplex_accessToken

				if mediaContainer.get("title2", "") != "By Folder":
					viewState = self.getViewStateForShowEntry(entryData)
					printl(f"viewState: {viewState}", self, "D")

#					if self.g_showUnSeenCounts:
#						entryData['title'] = entryData['title'] + " ("+ str(entryData["leafCount"]) + "/" + str(entryData["viewedLeafCount"]) + ")"
				else:
					entryData['tagType'] = "Directory"
					entryData["type"] = "Folder"
					viewState = None

				#Create URL based on whether we are going to flatten the season view
				if self.g_flattenShow:
					printl("Flattening all shows", self, "I")
					url = f"{self.http}://{server}/{entryData['key'].replace('children', 'allLeaves')}"
				else:
					url = f"{self.http}://{server}/{entryData['key']}"

				# add to fullList
				fullList.append(self.getFullListEntry(entryData, url, viewState))

			printl("", self, "C")
			return fullList, mediaContainer

	#===========================================================================
	#
	#===========================================================================
	def getSeasonsOfShow(self, url):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		fullList = []

		# get xml from url
		tree = self.getXmlTreeFromUrlPaged(url)
		server = str(self.getServerFromURL(url))

		if not tree:
			return [], {}
		else:
			# find coressponding tags in xml
			entries = tree.findall('Directory')
			printl(f"entries: {entries}", self, "D")

			# write global xml data to entryData
			mediaContainer = (dict(tree.items()))
			printl(f"mediaContainer: {mediaContainer}", self, "D")

			for entry in entries:
				entryData = (dict(entry.items()))
				printl(f"entryData: {entryData}", self, "D")

				if self.g_flattenShow:
					url = f"{self.http}://{server}{entryData['key']}"
					return self.getEpisodesOfSeason(url)

				entryData["currentViewMode"] = "ShowSeasons"
				entryData["nextViewMode"] = "ShowEpisodes"
				entryData['server'] = server
				entryData['tagType'] = "Episodes"

				# this is the case for show all epsiodes of show without season number
				if "type" not in entryData:
					entryData["type"] = "season"

				# now we populate entryData with the transcode data for images
				entryData = self.getImageData(entryData, entry, server)

				entryData['token'] = self.g_myplex_accessToken

				# if we are "all episodes" we do not have ratingKey - for this reason we set "key" as "ratingKey" form parent Mediacontainer but only if we are not in ByFolder mode
				if "ratingKey" not in entryData and mediaContainer.get("title2", "") != "By Folder" and "key" in mediaContainer:
					entryData["ratingKey"] = mediaContainer["key"]

				if mediaContainer.get("title2", "") != "By Folder":
					viewState = self.getViewStateForShowEntry(entryData)
				else:
					entryData['tagType'] = "Directory"
					entryData["type"] = "Folder"
					viewState = None

				url = f"{self.http}://{server}/{entryData['key']}"

				# add to fullList
				fullList.append(self.getFullListEntry(entryData, url, viewState))

			printl(f"fullList: {fullList}", self, "C")
			printl("", self, "C")
			return fullList, mediaContainer

	#===============================================================================
	#
	#===============================================================================
	def getImageData(self, entryData, entry, server, switchMedias=False):
		printl("", self, "S")

		if switchMedias:
			# we need this for example for episodes
			entryData['thumb'] = self.getImage(entry, server, myType="art")
			entryData['art'] = self.getImage(entry, server, myType="thumb")
		else:
			entryData['thumb'] = self.getImage(entry, server, myType="thumb")
			entryData['art'] = self.getImage(entry, server, myType="art")

		# in some cases there are other images
		if "parentThumb" in entryData:
			entryData['parentThumb'] = self.getImage(entry, server, myType="parentThumb")

		if "banner" in entryData:
			entryData['banner'] = self.getImage(entry, server, myType="banner")

		printl("", self, "C")
		return entryData
	#===============================================================================
	#
	#===============================================================================

	def getEpisodesOfSeason(self, url, directMode=False):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")
		nextViewMode = "play"

		if not directMode:
			currentViewMode = "ShowEpisodes"
		else:
			currentViewMode = "ShowEpisodesDirect"

		return self.getMediaData(url, tagType="Video", nextViewMode=nextViewMode, currentViewMode=currentViewMode, switchMedias=True)

	#===========================================================================
	#
	#===========================================================================
	def getMediaData(self, url, tagType, nextViewMode, currentViewMode, switchMedias=False, fromRemotePlayer=False, limit=None):
		printl("", self, "S")
		fullList = []

		# get xml from url
		tree = self.getXmlTreeFromUrlPaged(url, limit=limit)
		server = str(self.getServerFromURL(url))

		if not tree:
			return [], {}
		else:
			# find coressponding tags in xml
			entries = tree.findall(tagType)

			if fromRemotePlayer:
				# if there are no entries it might be that we are music for this reason we search for Track as well
				if not entries:
					tagType = "Track"
					entries = tree.findall(tagType)

			# write global xml data to entryData
			mediaContainer = (dict(tree.items()))
			printl(f"mediaContainer: {mediaContainer}", self, "D")

			for entry in entries:
				entryData = (dict(entry.items()))
				printl(f"entryData: {entryData}", self, "D")

				entryData["currentViewMode"] = currentViewMode
				entryData["nextViewMode"] = nextViewMode
				entryData['server'] = server
				entryData['tagType'] = tagType
				if "index" in entryData:
					entryData['title'] = f"{entryData['index']}. {entryData['title']}"
				entryData['genre'] = " / ".join(self.getListFromTag(entry, "Genre"))
				entryData['director'] = " / ".join(self.getListFromTag(entry, "Director"))
				entryData['cast'] = " / ".join(self.getListFromTag(entry, "Role"))
				entryData['writer'] = " / ".join(self.getListFromTag(entry, "Writer"))
				entryData['country'] = " / ".join(self.getListFromTag(entry, "Country"))

				# now we populate entryData with the transcode data for images
				entryData = self.getImageData(entryData, entry, server, switchMedias)

				entryData['token'] = self.g_myplex_accessToken

				# add part and media data to main data element
				mediaDataArr = self.getPartAndMediaDataFromEntry(entry)

				entryData["mediaDataArr"] = mediaDataArr

				# set seen state for picture handling in view
				seenVisu = self.getViewStatefromViewCount(entryData)

				# add to fullList
				fullList.append(self.getFullListEntry(entryData, url, seenVisu))

			# find coressponding tags in xml
			entries = tree.findall('Directory')

			for entry in entries:
				entryData = (dict(entry.items()))
				printl(f"directoryData: {entryData}", self, "D")

				entryData['server'] = str(server)
				entryData['tagType'] = "Directory"
				entryData["currentViewMode"] = currentViewMode
				entryData["nextViewMode"] = "ShowDirectory"
				if "type" not in entryData:
					entryData["type"] = "Folder"

				# dirty workaround for music
				if entryData["type"] == "album":
					entryData["nextViewMode"] = "ShowTracks"

				if entryData["type"] == "season":
					entryData["nextViewMode"] = "ShowEpisodes"
					if entryData.get("parentTitle") and entryData.get("index"):
						entryData["title"] = f"{entryData['parentTitle']} - " + _("Season") + " " + entryData["index"]

				# now we populate entryData with the transcode data for images
				entryData = self.getImageData(entryData, entry, server)

				# add to fullList
				fullList.append(self.getFullListEntry(entryData, url))

			printl("", self, "C")
			return fullList, mediaContainer

	#===============================================================================
	#
	#===============================================================================
	def getDirectoryData(self, url, nextViewMode, currentViewMode):
		printl("", self, "S")
		fullList = []

		# get xml from url
		tree = self.getXmlTreeFromUrlPaged(url)
		server = str(self.getServerFromURL(url))

		if not tree:
			return [], {}
		else:
			# find coressponding tags in xml
			entries = tree.findall("Directory")

			# write global xml data to entryData
			mediaContainer = (dict(tree.items()))
			printl(f"mediaContainer: {mediaContainer}", self, "D")

			for entry in entries:
				entryData = (dict(entry.items()))
				printl(f"entryData: {entryData}", self, "D")

				entryData['server'] = server
				entryData['tagType'] = "Directory"
				entryData["currentViewMode"] = currentViewMode
				entryData["nextViewMode"] = nextViewMode

				# now we populate entryData with the transcode data for images
				entryData = self.getImageData(entryData, entry, server)

				if "type" in entryData:
					if entryData["type"] == "album" or entryData["type"] == "artist":
						entryData['genre'] = " / ".join(self.getListFromTag(entry, "Genre"))
				else:
					entryData["type"] = "Folder"

				# add to fullList
				fullList.append(self.getFullListEntry(entryData, url))

			printl("", self, "C")
			return fullList, mediaContainer

	#===========================================================================
	#
	#===========================================================================s
	def getPartAndMediaDataFromEntry(self, entry):
		printl("", self, "S")
		mediaDataArr = []

		for child in entry:
			isMedia = False
			if child.tag == "Media":
				isMedia = True
				mediaData = (dict(child.items()))
				printl(f"mediaData: {mediaData}", self, "D")
				mediaData["Parts"] = []

			for babies in child:
				if babies.tag == "Part":
					partData = (dict(babies.items()))
					printl(f"partData:{partData}", self, "D")
					mediaData["Parts"].append(partData)

			if isMedia:
				mediaDataArr.append(mediaData)

		printl("", self, "C")
		return mediaDataArr

	#===========================================================================
	#
	#===========================================================================
	def setIpData(self):
		printl("", self, "S")

		self.g_host = "%d.%d.%d.%d" % tuple(self.g_serverConfig.ip.value)

		printl(f"using this serverIp: {self.g_host}", self, "I")
		printl(f"using this serverPort: {self.serverConfig_port}", self, "I")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setMyPlexData(self):
		printl("", self, "S")

		self.g_myplex_username = self.g_serverConfig.myplexUsername.value
		self.g_myplex_password = self.g_serverConfig.myplexPassword.value
		self.g_myplex_url = self.g_serverConfig.myplexUrl.value

		# signing in takes as long as plex.tv takes, and this is the main loop:
		# the first request does it, see signIn()
		self.needsSignIn = self.serverConfig_myplexToken == ""

		printl(f"plex.tvUrl: {self.g_myplex_url}", self, "D")
		printl(f"plex.tv_username: {self.g_myplex_username}", self, "D", True, 10)
		printl(f"plex.tv_password: {self.g_myplex_password}", self, "D", True, 6)
		printl(f"plex.tv_token: {self.serverConfig_myplexToken}", self, "D", True, 6)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def signIn(self, again=False):
		"""
		Sign in to plex.tv if there is no token yet. The requests do it by
		themselves. Never on the main loop: it takes 20 seconds or more if plex.tv
		does not answer.
		@param again: also if plex.tv did not answer the last time
		"""
		printl("", self, "S")

		with self.signInLock:
			if self.needsSignIn and (again or not self.g_error):
				self.serverConfig_myplexToken = self.getNewMyPlexToken()
				self.g_error = self.serverConfig_myplexToken is False

				# asking again is no use if plex.tv said no
				self.needsSignIn = self.g_error and self.lastResponse is None

				# not if it is the one of a Home user by now
				if self.headerIsOfAccount:
					self.setAccessTokenHeader(str(self.g_currentServer), self.serverConfig_myplexToken)
					self.headerIsOfAccount = True

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def prepareServerDict(self, resolvedMyPlexAddress, machineIdentifier):
		printl("", self, "S")

		self.g_serverDict = {}

		accessToken = None
		headerIsOfAccount = False

		if self.serverConfig_connectionType == "2":  # plex.tv
			printl("Adding plex.tv as server location", self, "D")

			if resolvedMyPlexAddress is not None:  # this is the case if we come from remote player
				response = self.getSharedServerForPlexUser()
				if response is False:
					# out of reach. The token that a screen got for this
					# address will do: the table is shared, and what is stored
					# below would erase it. With none we go on without, as the
					# server may not ask for one at home
					accessToken = self.get_rawTokenForServer(str(resolvedMyPlexAddress))
					servers = []
				else:
					servers = response.findall("Server")
				for server in servers:
					serverMachineIdentifier = server.get("machineIdentifier")
					if machineIdentifier == serverMachineIdentifier:
						accessToken = server.get("accessToken")

				self.g_serverDict = {'serverName': 'MYPLEX', 'address': resolvedMyPlexAddress, 'discovery': 'myplex', 'token': None, 'uuid': None, 'role': 'master'}
				self.g_currentServer = resolvedMyPlexAddress
			else:
				self.g_serverDict = {'serverName': 'MYPLEX', 'address': "my.plex.app", 'discovery': 'myplex', 'token': None, 'uuid': None, 'role': 'master'}

		else:
			if not self.g_host or self.g_host == "<none>":
				self.g_host = None

			elif not self.serverConfig_port:
				printl(f"No port defined. Using default of {DEFAULT_PORT}", self, "D")
				self.g_currentServer = f"{self.g_host}:{DEFAULT_PORT}"

			else:
				self.g_currentServer = f"{self.g_host}:{self.serverConfig_port}"
				printl(f"Settings hostname and port: {self.g_currentServer}", self, "D")

			if self.g_currentServer is not None:
				printl(f"g_currentServer: {self.g_currentServer}", self, "D")
				self.g_serverDict = {'serverName': self.serverConfig_Name, 'address': self.g_currentServer, 'discovery': 'local', 'token': None, 'uuid': None, 'role': 'master'}
			else:
				raise Exception

			# we have to set self.g_myplex_accessTokenDict here
			# because none will trigger empty tokens that are needed when we do not use plex.tv
			self.g_myplex_accessTokenDict = {}

			# just in case we use plex.tv also in local Lan we have to set the token data
			accessToken = None

			# precedence: manual token > local auth (plex.tv) tokens > nothing
			if self.serverConfig_accessToken:
				accessToken = self.serverConfig_accessToken

			elif self.serverConfig_localAuth:
				if self.serverConfig_myplexLocalToken:
					# this is the token we get from plex.tv if we are connected with a user that is not thw owner and should be limited to its sections as well
					#self.g_myplex_accessTokenDict[str(self.g_currentServer)] = self.serverConfig_myplexLocalToken
					accessToken = self.serverConfig_myplexLocalToken
				else:
					# this is the normal owner token
					#self.g_myplex_accessTokenDict[str(self.g_currentServer)] = self.serverConfig_myplexToken
					accessToken = self.serverConfig_myplexToken
					headerIsOfAccount = True

		# now we genereate and store all headers that are needed
		self.setAccessTokenHeader(address=str(self.g_currentServer), accessToken=accessToken)
		self.headerIsOfAccount = headerIsOfAccount

		printl(f"DreamPlex -> serverList is {self.g_serverDict}", self, "D")
		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getCurrentServer(self):
		printl("", self, "S")

		printl("", self, "C")
		return self.g_currentServer

	#===========================================================================
	#
	#===========================================================================
	def setAccessTokenHeader(self, address, accessToken, serverVersion=None):
		printl("", self, "S")

		self.headerIsOfAccount = False

		#if address not in self.g_myplex_accessTokenDict:
		self.g_myplex_accessTokenDict[address] = {}

		uToken = self.getAuthDetails({'token': accessToken})
		#printl("uToken: " +  str(uToken), self, "D", True, 6)
		self.g_myplex_accessTokenDict[address]["uToken"] = uToken

		hToken = self.getAuthDetails({'token': accessToken}, False)
		#printl("hToken: " +  str(hToken), self, "D", True, 6)
		self.g_myplex_accessTokenDict[address]["hToken"] = hToken

		aToken = self.getAuthDetails({'token': accessToken}, prefix="?")
		#printl("aToken: " +  str(aToken), self, "D", True, 6)
		self.g_myplex_accessTokenDict[address]["aToken"] = aToken

		# keep the bare token around for URL building (playback URLs are
		# fetched by the media player which cannot send headers)
		rawToken = accessToken
		if rawToken in (None, "", "None"):
			rawToken = None
		self.g_myplex_accessTokenDict[address]["rawToken"] = rawToken

		if serverVersion is not None:
			self.g_myplex_accessTokenDict[address]["serverVersion"] = serverVersion

		# we print the content of g_myplex_accesTokeDict later to not have it to often in logs

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def leaveOnError(self):
		printl("", self, "S")

		mainMenuList = []
		mainMenuList.append((_("Press exit to return"), "", "messageEntry"))
		mainMenuList.append((_("If you are using plex.tv"), "", "messageEntry"))
#		mainMenuList.append((_("please check if python-pyopenssl is installed."), "", "messageEntry"))
		mainMenuList.append((_("You can use Systemcheck in the menu."), "", "messageEntry"))

		printl("", self, "C")
		return mainMenuList

	#=============================================================================
	#
	#=============================================================================
	def loadSectionCache(self):
		printl("", self, "S")

		self.sectionCache = f"{config.plugins.dreamplex.cachefolderpath.value}{'sections'}.cache"
		try:
			fd = open(self.sectionCache, "rb")
			self.g_sectionCache = pickle.load(fd)
			fd.close()
			printl("section chache data loaded", self, "D")
			self.sectionCacheLoaded = True
		except Exception:
			printl("section chache data not loaded", self, "D")
			self.g_sectionCache = {}

		printl("", self, "C")

	#=============================================================================
	#
	#=============================================================================
	def saveSectionCache(self):
		printl("", self, "S")

		# the new stamp of a section is saved here, on entering the server and
		# before any of its lists is asked for: a list saved under the stamp
		# before would be read from then on as if it were of this one
		for myUuid in self.changedSections:
			self.forgetSectionLists(myUuid)

		fd = open(self.sectionCache, "wb")
		pickle.dump(self.g_sectionCache, fd, 2)  # pickle.HIGHEST_PROTOCOL
		fd.close()

		printl("", self, "C")

	#=============================================================================
	#
	#=============================================================================
	def forgetSectionLists(self, myUuid):
		printl("", self, "S")

		folder = config.plugins.dreamplex.cachefolderpath.value
		try:
			for name in os.listdir(folder):
				if name.startswith(f"{myUuid}_") and name.endswith(".cache"):
					os.remove(os.path.join(folder, name))
		except Exception as e:
			printl(f"could not remove the saved lists of {myUuid}: {e}", self, "D")

		printl("", self, "C")

	#=============================================================================
	#
	#=============================================================================
	def updateSectionCache(self, entryData):
		printl("", self, "S")

		myUuid = entryData.get('uuid', 'Unknown')
		updatedAt = entryData.get('updatedAt', 'Unknown')
		stamp = self.getSectionStamp(entryData)
		printl(f"uuid: {myUuid}", self, "D")
		printl(f"updatedAt: {updatedAt}", self, "D")
		printl(f"stamp: {stamp}", self, "D")
		source = "plex"

		# 'updatedAt' is saved as it always was: it is all that a version up to
		# 2.3.28 reads, with int(). Such a version saved no 'stamp', so its
		# sections count as changed the first time: their lists can be old
		try:
			if not self.sectionCacheLoaded:
				printl("adding data to section cache  ...", self, "D")
				self.g_sectionCache[myUuid] = {'updatedAt': updatedAt, 'stamp': stamp}
				self.g_sectionCache[myUuid]["source"] = "plex"
				self.changedSections.append(myUuid)

			elif self.sectionCacheLoaded and myUuid != "Unknown" and stamp is not None:
				printl("searching in cache ...", self, "D")

				# check if uuid is in dict
				if myUuid in self.g_sectionCache:
					if self.g_sectionCache[myUuid].get("stamp") == stamp:
						printl("unchanged data, using cache data ...", self, "D")
						self.g_sectionCache[myUuid]["source"] = "cache"
					else:
						printl("updating existing uuid in cache ...", self, "D")
						self.g_sectionCache[myUuid] = {'updatedAt': updatedAt, 'stamp': stamp}
						self.g_sectionCache[myUuid]["source"] = "plex"
						self.changedSections.append(myUuid)
				else:
					printl("new uuid found, updating cache ...", self, "D")
					self.g_sectionCache[myUuid] = {'updatedAt': updatedAt, 'stamp': stamp}
					self.g_sectionCache[myUuid]["source"] = "plex"
					self.changedSections.append(myUuid)
			else:
				printl("uuid or stamp are unknown", self, "D")
				# whether the section changed cannot be told: its lists are
				# asked for this time. What is saved of it stays as it is
				if myUuid in self.g_sectionCache:
					self.g_sectionCache[myUuid]["source"] = "plex"
		except Exception as e:
			printl("something went wrong with section cache", self, "D")
			printl(f"error: {e}", self, "D")

		printl("", self, "C")
		return source

	#=============================================================================
	#
	#=============================================================================
	def getStampsOfSection(self, section):
		"""
		What a server says of when a section changed, as one text, and None if
		it says nothing. "updatedAt" alone does not tell: a server read in
		2026-12 had sections with an "updatedAt" of the year before and titles
		added that morning. It had moved "scannedAt", with each scan, and
		"contentChangedAt". Whichever of the three moves, the section is taken
		as changed: a scan that finds nothing new is one more request.
		"""
		stamps = [section.get(name) for name in ("updatedAt", "scannedAt", "contentChangedAt")]
		if stamps == [None, None, None]:
			return None

		return "/".join([str(stamp) for stamp in stamps])

	#=============================================================================
	#
	#=============================================================================
	def getSectionStamp(self, entryData):
		"""
		The stamp a section is compared by, None if it is not known.

		plex.tv gives a section one "updatedAt", its own, and on the day it
		was read it had not moved with the titles of that morning either:
		there the stamps are those of the server of the section. plex.tv's is
		not one of them: read again the day after, it was the "scannedAt" of
		the server, come some hours after the scan. Beside them it would ask
		for the lists a second time, for a scan already asked for.
		"""
		printl("", self, "S")

		if self.serverConfig_connectionType == "2":  # plex.tv
			address = str(entryData.get("address"))
			self.loadSectionsOfServer(address)
			stamp = self.g_sectionStamps.get(address, {}).get(entryData.get("uuid"))
		else:
			stamp = self.getStampsOfSection(entryData)

		printl("", self, "C")
		return stamp

	#=============================================================================
	#
	#=============================================================================
	def getAllSectionsXmlTree(self):
		printl("", self, "S")

		# get xml as tree
		if self.serverConfig_connectionType == "2":  # plex.tv

			if self.serverConfig_myplexToken == "ERROR":
				self.lastError = _("plex.tv Token error:\nCheck Username and Password.\n%s") % self.serverConfig_myplexToken
				return False
			else:
				tree = self.getXmlTreeFromPlex('/pms/system/library/sections')

		else:
			tree = self.getXmlTreeFromUrl(f"{self.http}://{self.g_serverDict['address']}/library/sections")

		printl("", self, "C")
		return tree

	#===============================================================================
	#
	#===============================================================================
	def getSharedServerForPlexUser(self, token=None):
		printl("", self, "S")

		xmlResponse = self.getXmlTreeFromPlex('/pms/servers', token=token)

		printl("", self, "C")
		return xmlResponse

	#===============================================================================
	#
	#===============================================================================
	def getHomeUsersFromPlex(self):
		printl("", self, "S")

		xmlResponse = self.getXmlTreeFromPlex('/api/home/users')

		printl("", self, "C")
		return xmlResponse

	#===============================================================================
	#
	#===============================================================================
	def switchHomeUser(self, userId, pin):
		printl("", self, "S")

		xmlResponse = self.getXmlTreeFromPlex(f"/api/home/users/{userId}/switch?pin={pin}", requestType="POST")

		printl("", self, "C")
		return xmlResponse

	#===============================================================================
	#
	#===============================================================================
	def getPlexUserTokenForLocalServerAuthentication(self, ipInConfig, token=None):
		printl("", self, "S")

		printl(f"ipInConfig = {ipInConfig}", self, "D")
		xmlResponse = self.getSharedServerForPlexUser(token)

		if xmlResponse is False:  # plex.tv out of reach, see getXmlTreeFromPlex()
			printl("", self, "C")
			return False

		servers = xmlResponse.findall('Server')

		for server in servers:
			entryData = (dict(server.items()))
			localAddresses = entryData["localAddresses"]
			if ipInConfig in localAddresses:
				printl("", self, "C")
				return entryData["accessToken"]

		printl("No ip match!!!!!!", self, "D")
		printl("", self, "C")
		return False

	#===============================================================================
	#
	#===============================================================================
	def getContentUrl(self, address, path):
		printl("", self, "S")

		contentUrl = f"{self.http}://{address}{path}"

		printl(f"contentUrl = {contentUrl}", self, "D")
		printl("", self, "C")
		return contentUrl

	#====================================================================
	#
	#====================================================================
	def getAuthDetails(self, details, url_format=True, prefix="&"):
		"""
		Takes the token and creates the required arguments to allow
		authentication.  This is really just a formatting tools
		@input: token as dict, style of output [opt] and prefix style [opt]
		@return: header string or header dict
		"""
		printl("", self, "S")

		token = details.get('token', None)
		printl(f"token: {token}", self, "D", True, 8)
		if url_format:
			if token is not None:
				printl("", self, "C")
				return f"{prefix}X-Plex-Token={token}"
			else:
				printl("", self, "C")
				return ""
		else:
			if token is not None:
				printl("", self, "C")
				return {'X-Plex-Token': token}
			else:
				printl("", self, "C")
				return {}

	#============================================================================
	#
	#============================================================================
	def getNewMyPlexToken(self):
		"""
		Get a new plex.tv Token from plex.tv API. Never on the main loop, see
		signIn()
		@input: nothing
		@return: plex.tv token, or False. Then lastResponse is what plex.tv said,
			and None if nobody answered: lastError tells why
		"""
		printl("", self, "S")

		printl("Getting new token", self, "I")
		self.lastResponse = None

		# `(user or password) == ""` only caught an empty USERNAME: with a user
		# set and no password it evaluated the username, so we went on to send
		# Basic base64("user:") and plex.tv answered a confusing 401 "Invalid
		# email, username, or password". Check both, and say what is missing.
		if not self.g_myplex_username or not self.g_myplex_password:
			printl("Missing plex.tv credentials in config...", self, "D")
			self.lastResponse = _("plex.tv username or password missing in the server settings")

			printl("", self, "C")
			return False

		up = f"{self.g_myplex_username}:{self.g_myplex_password}"
		base64string = b64encode(up.encode())
		base64string = base64string.decode()

		myplex_header = getPlexHeader(self.g_sessionID)
		myplex_header['Authorization'] = f"Basic {base64string}"
		myplex_header['X-Plex-Username'] = self.g_myplex_username

		# same as getXmlTreeFromPlex: a plex.tv HTTPS failure (network or an
		# old box's OpenSSL) must not crash the login, just report no token
		try:
			conn = HTTPSConnection(PLEXTV_SERVER, timeout=20, port=443, context=getSslContext(PLEXTV_SERVER))
			conn.request(url="/users/sign_in.xml", method="POST", headers=myplex_header)
			data = conn.getresponse()
			response = data.read()
		except Exception as e:
			self.lastError = _("Could not reach plex.tv:\n%s") % str(e)
			printl(f"plex.tv sign_in failed: {e}", self, "W")
			printl("", self, "C")
			return False

		response = response.decode("UTF-8")

		try:
			xmlResult = etree.fromstring(response)
			entryData = (dict(xmlResult.items()))
			myId = entryData['id']
			token = entryData['authenticationToken']

		except Exception:
			token = None
			myId = None

		if token is None or myId is None:
			self.lastResponse = response

			printl("", self, "C")
			return False
		else:
			self.serverConfig_myplexToken = token
			self.serverConfig_myplexId = myId
			callOnMainLoop(self.storeMyPlexToken, token, myId)

		printl(f"token: {token}", self, "D", True, 8)
		printl(f"id: {myId}", self, "D")
		printl("", self, "C")
		return token

	#============================================================================
	#
	#============================================================================
	def storeMyPlexToken(self, token, myId):
		printl("", self, "S")

		settings = self.g_serverConfig

		# the settings can change while plex.tv answers, or go back to what they
		# were: the token of one account is not stored with the user of another
		if (settings.myplexUsername.value, settings.myplexPassword.value) == (self.g_myplex_username, self.g_myplex_password):
			settings.myplexTokenUsername.value = self.g_myplex_username
			settings.myplexTokenUsername.save()
			settings.myplexToken.value = token
			settings.myplexToken.save()
			settings.myplexId.value = myId
			settings.myplexId.save()

		printl("", self, "C")

	#============================================================================
	#
	#============================================================================
	def getLastResponse(self):
		printl("", self, "S")

		printl("", self, "C")
		return self.lastResponse

	#============================================================================
	#
	#============================================================================
	def doRequest(self, url, myType="GET", extraHeaders=None):
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		# whatever comes of it: the server may not ask for a token at home
		self.signIn()

		currentUrl = url if "://" in url else f"{self.http}://{url}"
		redirectsLeft = 3
		server = self.getServerFromURL(currentUrl)

		try:
			while True:
				server = self.getServerFromURL(currentUrl)
				urlPath = self.getUrlPathFormURL(currentUrl)
				self.urlPath = urlPath

				if currentUrl.startswith("https"):
					conn = HTTPSConnection(server, timeout=CONNECT_TIMEOUT, context=getSslContext(server))
				else:
					conn = HTTPConnection(server, timeout=CONNECT_TIMEOUT)
				conn.connect()
				conn.sock.settimeout(ANSWER_TIMEOUT)

				# the very first time it is none
				# we also have to check if the server that where used changed meanwhile
				#if self.authHeader is None or server != self.lastHeaderForServer:

				authHeaderPartOne = self.get_hTokenForServer(server)
				#print("authHeaderPartOne " + str(authHeaderPartOne))
				self.lastHeaderForServer = server

				# if self.g_sessionID is None:
				# 	self.g_sessionID=str(uuid.uuid4())

				authHeaderPartTwo = getPlexHeader(self.g_sessionID)

				if authHeaderPartOne and authHeaderPartTwo:
					self.authHeader = dict(list(authHeaderPartOne.items()) + list(authHeaderPartTwo.items()))
				elif authHeaderPartTwo:
					self.authHeader = dict(list(authHeaderPartTwo.items()))
				else:
					self.authHeader = {}

				if extraHeaders:
					self.authHeader.update(extraHeaders)

				#printl("header: " + str(self.authHeader), self, "D")
				conn.request(myType, urlPath, headers=self.authHeader)

				data = conn.getresponse()
				status = int(data.status)

				if status in (301, 302, 303, 307, 308):
					location = data.getheader('Location')
					printl("status %d, following Location: %s" % (status, str(location)), self, "I")

					if not location or redirectsLeft <= 0:
						error = f"HTTP redirect error: {status} at {currentUrl}"
						printl(error, self, "D")
						self.lastError = error

						printl("", self, "C")
						return False

					redirectsLeft -= 1
					# Location may be absolute or relative
					currentUrl = urljoin(currentUrl, location)

					if status == 303:
						myType = "GET"

					continue

				elif status >= 400:
					error = f"HTTP response error: {data.status} {data.reason}"
					printl(error, self, "D")
					self.lastError = error

					printl("", self, "C")
					return False

				else:
					link = data.read()

					printl("", self, "C")
					return link

		except socket.gaierror:
			error = f"Unable to lookup host: {server}\nCheck host name is correct"
			printl(error, self, "D")
			self.lastError = error

			printl("", self, "C")
			return False

		except socket.error as msg:
			error = f"Unable to connect to {server}\nReason: {msg}"
			self.lastError = error
			printl(error, self, "D")

			printl("", self, "C")
			return False

		except Exception as ex:
			traceback.print_exc()
			printl(f"error: {ex}", self, "D")

	#========================================================================
	#
	#========================================================================
	def mediaType(self, partData, server):
		printl("", self, "S")
		stream = partData['key']
		myFile = encodeThat(partData['file'])
		self.fallback = False
		self.locations = ""

		# a new media starts here, and the transcode this may kick off has
		# to be filed under the same session as the playback itself
		self.g_playSessionID = newPlaybackId()
		printl(f"playback session: {self.g_playSessionID}", self, "D")

		#First determine what sort of 'file' file is
		printl(f"physical file location: {myFile}", self, "I")
		try:
			if myFile[0:2] == "\\\\":
				printl("Looks like a UNC", self, "I")
				myType = "UNC"
			elif myFile[0:1] == "/" or myFile[0:1] == "\\":
				printl("looks like a unix file", self, "I")
				myType = "unixfile"
			elif myFile[1:3] == ":\\" or myFile[1:2] == ":/":
				printl("looks like a windows file", self, "I")
				myType = "winfile"
			else:
				printl("uknown file type", self, "I")
				printl(f"file = {myFile}", self, "I")
				myType = "notsure"
		except Exception:
				printl("uknown file type", self, "I")
				printl(f"file = {myFile}", self, "I")
				myType = "notsure"

		self.currentFile = myFile
		self.currentType = myType

		# 0 is linux local mount override
		if self.g_stream == "0":
			#check if the file can be found locally
			if myType == "unixfile" or myType == "winfile" or myType == "UNC":

				tree = getXmlContent(f"{config.plugins.dreamplex.configfolderpath.value}mountMappings")

				self.serverID = str(self.g_serverConfig.id.value)
				printl(f"serverID: {self.serverID}", self, "D")

				if tree is not None:
					for entry in tree.findall("server"):
						printl(f"servername: {entry.get('id')}", self, "D")
						if str(entry.get('id')) == str(self.serverID):

							for mapping in entry.findall('mapping'):
								self.lastMappingId = mapping.attrib.get("id")
								remotePathPart = mapping.attrib.get("remotePathPart")
								localPathPart = mapping.attrib.get("localPathPart")
								printl(f"self.lastMappingId: {self.lastMappingId}", self, "D")
								printl(f"remotePathPart: {remotePathPart}", self, "D")
								printl(f"localPathPart: {localPathPart}", self, "D")

								locationCheck = self.checkFileLocation(remotePathPart, localPathPart)

								# if we find the media within the provided location we leave
								if locationCheck:
									return locationCheck

				printl("Sorry I didn't find the file on the provided locations", self, "I")

			self.fallback = True
			printl("No local mount override possible ... switching to transcoded mode", self, "I")

			self.g_stream = "1"

		# 1 is stream no matter what
		if self.g_stream == "1":
			printl("Selecting stream", self, "I")
			printl("", self, "C")
			return f"{self.http}://{server}{stream}"

		# 2 is use SMB or afp override
		elif self.g_stream == "2":
			if self.g_stream == "2":
				protocol = "smb"
			else:
				protocol = "afp"

			printl("Selecting smb/unc")
			if myType == "UNC":
				filelocation = f"{protocol}:" + myFile.replace("\\", "/")
			else:
				#Might be OSX type, in which case, remove Volumes and replace with server
				server = server.split(':')[0]
				loginstring = ""

				if self.g_nasoverride == "true":
					if not self.g_nasoverrideip == "":
						server = self.g_nasoverrideip
						printl(f"Overriding server with: {server}", self, "I")

					nasuser = self.g_nasuserid
					if not nasuser == "":
						loginstring = f"{self.g_nasuserid}:{self.g_naspass}@"
						printl(f"Adding AFP/SMB login info for user {nasuser}", self, "I")

				if myFile.find('Volumes') > 0:
					filelocation = f"{protocol}:/{myFile.replace('Volumes', loginstring + server)}"
				else:
					if myType == "winfile":
						filelocation = f"{protocol}://{loginstring}{server}/{myFile[3:]}"
					else:
						#else assume its a file local to server available over smb/samba (now we have linux PMS).  Add server name to file path.
						filelocation = f"{protocol}://{loginstring}{server}{myFile}"

			if self.g_nasoverride == "true" and self.g_nasroot != "":
				#Re-root the file path
				printl(f"Altering path {filelocation} so root is: {self.g_nasroot}", self, "I")
				if f"/{self.g_nasroot}/" in filelocation:
					components = filelocation.split('/')
					index = components.index(self.g_nasroot)
					for i in range(3, index):
						components.pop(3)
					filelocation = '/'.join(components)
		else:
			printl("No option detected, streaming is safest to choose", self, "I")
			filelocation = f"{self.http}://{server}{stream}"

		printl(f"Returning URL: {filelocation}", self, "I")
		printl("", self, "C")
		return filelocation

	#===========================================================================
	#
	#===========================================================================

	def checkFileLocation(self, remotePathPart, localPathPart):
		"""The file of the server at the place where the receiver has it mounted."""
		printl("", self, "S")

		remoteFile = self.currentFile
		if self.currentType in ("winfile", "UNC"):
			# whatever kind of slashes was typed in
			remoteFile, remotePathPart = remoteFile.replace("\\", "/"), remotePathPart.replace("\\", "/")

		result = False
		if remotePathPart and remotePathPart in remoteFile:
			localFile = remoteFile.replace(remotePathPart, localPathPart, 1)
			while "//" in localFile:
				localFile = localFile.replace("//", "/")

			# a Mac spells an umlaut with two characters, the others with one
			for candidate in (localFile, unquote(localFile), normalize("NFC", localFile), normalize("NFD", localFile)):
				if isfile(candidate):
					printl("Local file found, will use this", self, "I")
					result = f"file:{candidate}"
					break
			else:
				self.locations += f"{localFile}\n"

		printl("", self, "C")
		return result

	#===========================================================================
	#
	#===========================================================================
	def getStreamDataById(self, server, myId, loadExtraData=False):
		printl("", self, "S")

		printl("Gather media stream info", self, "I")

		#get metadata for audio and subtitle
		suburl = f"{self.http}://{server}/library/metadata/{myId}"

		if loadExtraData:
			suburl += "?checkFiles=1&includeExtras=1&includeRelated=1&includeRelatedCount=0"
		else:
			suburl += "?includeMarkers=1&includeChapters=1"

		self.g_currentServer = server
		printl(f"g_currentServer: {self.g_currentServer}", self, "D")

		html = self.doRequest(suburl)
		printl(f"retrived html: {html}", self, "D")

		tree = None

		try:
			tree = etree.fromstring(html)
		except Exception as e:
			printl(f"Exception: {e}", self, "D")
			self.lastResponse = str(html)

		printl("", self, "C")
		return tree

	#===========================================================================
	#
	#===========================================================================
	def getSelectedSubtitleDataById(self, server, myId, forcedOnly=False):  # mh : added forcedOnly param
		printl("", self, "S")
		printl(f"server +  myId: {server} / {myId}", self, "D")

		tree = self.getStreamDataById(server, myId)
		if tree is None:
			printl("error getStreamDataById is None", self, "D")
			return {}

		fromParts = tree.iter('Part')
		partitem = None
		#Get the Parts info for media type and source selection
		for part in fromParts:
			try:
				partitem = part.get('id'), part.get('file')
			except Exception:
				pass

		tags = tree.iter('Stream')

		printl(f"Part Item: {partitem}", self, "I")

		selectedSubtitle = {'id': -1,
							'index': -1,
							'language': "Disabled",
							'languageCode': "NA",
							'format': "Disabled",
							'partid': partitem[0]
							}
		for bits in tags:
			stream = dict(bits.items())
			printl(f"mh: stream={stream}", self, "D")

			selected = stream.get('selected', "")
			default = stream.get('default', "")

			if stream['streamType'] == '3' and (selected == '1' or default == '1'):  # subtitle #mh: treat default same as selected
				try:
					index = stream.get('index', "-1")
					#mh : handle forced only
					reject = False
					if forcedOnly:
						streamForced = stream.get('forced', "")
						printl(f"mh: streamForced={streamForced}", self, "D")
						if streamForced != '1':
							reject = True
					if reject:
						printl("mh: subtitle rejected as not forced", self, "D")
					else:
					#
						selectedSubtitle = {'id': stream['id'],
									'index': index,
									'language': stream['language'],
									'languageCode': stream['languageCode'],
									'format': stream['format'],
									'partid': partitem[0]
							}
						printl(f"selectedSubtitle = {selectedSubtitle}", self, "D")
				except Exception:
					printl("Unable to read subtitles due to XML parsing error", self, "E")

		printl("", self, "C")
		return selectedSubtitle

	#===========================================================================
	#
	#===========================================================================
	def getSubtitlesById(self, server, myId):
		"""
		sample:
		<Stream id="25819" streamType="3" selected="1" default="1" index="4" language="Deutsch" languageCode="ger" format="srt"/>
		<Stream id="25820" streamType="3" index="5" language="English" languageCode="eng" format="srt"/>
		"""
		printl("", self, "S")

		subtitlesList = []

		tree = self.getStreamDataById(server, myId)
		if tree is None:
			printl("error getStreamDataById is None", self, "D")
			return {}

		fromParts = tree.iter('Part')
		partitem = None
		#Get the Parts info for media type and source selection
		for part in fromParts:
			try:
				partitem = part.get('id'), part.get('file')
			except Exception:
				pass

		tags = tree.iter('Stream')

		subtitle = {'id': 0,
				'language': "None",
						'partid': partitem[0],
				'forced': False
					}

		subtitlesList.append(subtitle)
		for bits in tags:
			stream = dict(bits.items())
			if stream['streamType'] == '3':  # subtitle
				# <Stream id="217871" streamType="3" selected="1" default="1" forced="1" codec="srt" index="2" language="Deutsch" languageCode="ger" codecID="S_TEXT/UTF8" format="srt" title="" />
				# <Stream id="217865" key="/library/streams/217865" streamType="3" selected="1" codec="srt" format="srt" />

				try:
					subtitleId = stream['id']
					myFormat = stream['format']
					partid = partitem[0]

					codec = stream.get('codec', None)
					selected = stream.get('selected', False)
					language = stream.get('language', 'unbekannt')
					languageCode = stream.get('languageCode', 'Unknown')
					index = stream.get('index', None)
					default = stream.get('default', False)

					forced = stream.get('forced', False)
					if forced == "1":
						forced = True

					subtitle = {'id': subtitleId,
										'index': index,
										'language': language,
										'languageCode': languageCode,
										'myFormat': myFormat,
										'partid': partid,
										'selected': selected,
										'codec': codec,
										'default': default,
										'forced': forced
								}

					printl(f"subtitle = {subtitle}", self, "D")

					subtitlesList.append(subtitle)
				except Exception:
					printl("Unable to set subtitles due to XML parsing error", self, "E")
					pass

		printl(f"subtitlesList = {subtitlesList}", self, "D")

		printl("", self, "C")
		return subtitlesList

	#===========================================================================
	#
	#===========================================================================
	def getAudioById(self, server, myId):
		"""
		sample:
		<Stream id="25819" streamType="3" selected="1" default="1" index="4" language="Deutsch" languageCode="ger" format="srt"/>
		<Stream id="25820" streamType="3" index="5" language="English" languageCode="eng" format="srt"/>
		"""
		printl("", self, "S")

		audioList = []

		tree = self.getStreamDataById(server, myId)
		if tree is None:
			printl("error getStreamDataById is None", self, "D")
			return []

		fromParts = tree.iter('Part')
		partitem = None
		#Get the Parts info for media type and source selection
		for part in fromParts:
			try:
				partitem = part.get('id'), part.get('file')
			except Exception:
				pass

		tags = tree.iter('Stream')

		for bits in tags:
			stream = dict(bits.items())
			if stream['streamType'] == '2':  # audio
				try:
					audio = {'id': stream.get('id', -1),
										'index': stream.get('index', -1),
										'language': stream.get('language', 'Unknown'),
										'languageCode': stream.get('languageCode', 'Ukn'),
										'format': stream.get('format', 'UKN'),
										'partid': partitem[0],
										'selected': stream.get('selected', 0)
								}

					audioList.append(audio)
				except Exception:
					printl("Unable to set audio due to XML parsing error", self, "E")
					pass

		printl(f"audioList = {audioList}", self, "D")

		printl("", self, "C")
		return audioList

	#===========================================================================
	#
	#===========================================================================
	def setSubtitleById(self, server, sub_id, part_id):
		printl("", self, "S")

		url = f"{self.http}://{server}/library/parts/{part_id}?subtitleStreamID={sub_id}"

		#mh : detect if subtitle none has been selectd
		self.g_setSubtitleById_None = (sub_id == 0)
		printl(f"mh: sub_id={sub_id}", self, "D")
		printl(f"mh: g_setSubtitleById_None={self.g_setSubtitleById_None}", self, "D")

		self.doRequest(url, myType="PUT")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setAudioById(self, server, audio_id, part_id):
		printl("", self, "S")

		url = f"{self.http}://{server}/library/parts/{part_id}?audioStreamID={audio_id}"

		self.doRequest(url, myType="PUT")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getTimes(self, fromVideo):
		"""
		@return: the intro and the credits of a title, and its chapters, all in
			seconds. The server knows the first two only with a Plex Pass
		"""
		markers, chapters = [], []
		for tag, times, key in (("Marker", markers, "type"), ("Chapter", chapters, "title")):
			previous = 0
			for entry in fromVideo.iter(tag):
				try:
					start, end = int(entry.get("startTimeOffset", 0)) // 1000, int(entry.get("endTimeOffset", 0)) // 1000
				except ValueError:
					continue
				if start >= previous:
					times.append({key: entry.get(key) or entry.get("tag") or "", "start": start, "end": end})
					previous = start
		return markers, chapters

	#===========================================================================
	#
	#===========================================================================
	def getAudioSubtitlesMedia(self, server, myId, myType, loadExtraData):
		"""
		Cycle through the Parts sections to find all "selected" audio and subtitle streams
		If a stream is marked as selected=1 then we will record it in the dict
		Any that are not, are ignored as we do not need to set them
		We also record the media locations for playback decision later on
		"""
		printl("", self, "S")

		tree = self.getStreamDataById(server, myId, loadExtraData)

		parts = []
		partsCount = 0
		contents = ""
		subtitle = {}
		subCount = 0
		audio = {}
		audioCount = 0
		external = {}
		videoData = {}
		mediaData = {}
		subOffset = -1
		audioOffset = -1
		selectedSubOffset = -1
		selectedAudioOffset = -1

		streamData = {'contents': contents,
					'audio': audio,
					'audioCount': audioCount,
					'subtitle': subtitle,
					'subCount': subCount,
					'external': external,
					'parts': parts,
					'partsCount': partsCount,
					'videoData': videoData,
					'mediaData': mediaData,
					'subOffset': selectedSubOffset,
					'audioOffset': selectedAudioOffset}

		self.g_SelectedEmbeddedSubtitleData = None  # mh

		if not tree:
			return streamData
		else:
			fromVideo = tree.find(myType)  # Track or Video

			videoData['title'] = fromVideo.get('title', "")
			videoData['tagline'] = fromVideo.get('tagline', "")
			videoData['summary'] = fromVideo.get('summary', "")
			videoData['year'] = fromVideo.get('year', "")
			videoData['studio'] = fromVideo.get('studio', "")
			videoData['viewOffset'] = fromVideo.get('viewOffset', 0)
			videoData['duration'] = fromVideo.get('duration', 0)
			videoData['contentRating'] = fromVideo.get('contentRating', "")
			videoData['markers'], videoData['chapters'] = self.getTimes(fromVideo)

			# the server has these at each version, not at the title
			versions = fromVideo.findall("Media")
			for name in ("audioCodec", "videoCodec", "videoResolution", "videoFrameRate"):
				mediaData[name] = fromVideo.get(name) or (versions[0].get(name, "") if versions else "")
			mediaData["audioCodecs"] = [x.get("audioCodec", "") for x in versions]

			contents = "type"

			partId = -1  # mh

			if loadExtraData:
				extraContent = tree.find(f"{myType}/Extras")  # extra content
				if extraContent is not None:
					for video in extraContent.findall("Video"):
						for media in video.findall("Media"):
							for part in media.findall("Part"):
								try:
									# cloud extras have no width/height, keep them anyway
									label = f"{video.get('type', 'extra')}: {video.get('title', '')}"
									if media.get("width") and media.get("height"):
										label += f" ({media.get('width')}x{media.get('height')})"
									bits = (part.get('key'), label, part.get('container'),
										video.get("type"), video.get("duration"), video.get("ratingKey"))
									parts.append(bits)
									partsCount += 1
								except Exception as e:
									printl(f"skipping unparseable extra: {e}", self, "D")

				# modern PMS references the main trailer via primaryExtraKey;
				# resolve it when the Extras subtree gave nothing playable
				if partsCount == 0:
					primaryExtraKey = fromVideo.get('primaryExtraKey')
					if primaryExtraKey:
						extraId = str(primaryExtraKey).rstrip('/').split('/')[-1]
						extraTree = self.getStreamDataById(server, extraId)
						try:
							extraVideo = extraTree.find('Video')
							extraPart = extraTree.find('Video/Media/Part')
							bits = (extraPart.get('key'),
								f"{extraVideo.get('type', 'trailer')}: {extraVideo.get('title', '')}",
								extraPart.get('container'), extraVideo.get('type', 'clip'),
								extraVideo.get('duration'), extraVideo.get('ratingKey', extraId))
							parts.append(bits)
							partsCount += 1
						except Exception as e:
							printl(f"primaryExtraKey not playable: {e}", self, "W")
			else:
				# every <Media> child is a playable VERSION of the item (e.g.
				# 1080p and 4K); collect the parts of all of them so the
				# player can offer a choice - upstream only read the first one
				versionedParts = []
				for mediaIndex, media in enumerate(tree.findall(f"{myType}/Media")):
					for part in media.findall("Part"):
						versionedParts.append((mediaIndex, media, part))

				#Get the Parts info for media type and source selection
				for mediaIndex, media, part in versionedParts:
					printl(f"part.attrib: {part.attrib}", self, "D")

					partId = part.attrib['id']  # mh

					try:
						# indexes 0-4 are consumed by DP_Player/mediaType;
						# 5-6 label the version in the selection dialog,
						# 7 is the mediaIndex for the universal transcoder and
						# 8 the HDR kind ("" for SDR), which labels it too
						bits = (part.get('key'), part.get('file'), part.get('container'),
							part.get('size'), part.get('duration'),
							media.get('videoResolution'), media.get('videoCodec'),
							mediaIndex, videoRangeOfPart(part))
						parts.append(bits)
						partsCount += 1
					except Exception as e:
						printl(f"Error: {e}", self, "D")

					# audio/subtitle stream preselection keeps reading only the
					# first version, exactly like before
					if myType == "Video" and mediaIndex == 0:
						if self.g_streamControl == "1" or self.g_streamControl == "2":

							contents = "all"
							fromStream = part.iter('Stream')
							printl(f"fromStream: {fromStream}", self, "D")
							#streamType: The type of media stream/track it is (1 = video, 2 = audio, 3 = subtitle)

							for bits in fromStream:
								printl(f"bits.attrib: {bits.attrib}", self, "D")
								stream = dict(bits.items())
								printl(f"stream: {stream}", self, "D")
								if stream['streamType'] == '2':  # audio
									audioCount += 1
									audioOffset += 1
									try:
										if stream['selected'] == "1":
											printl(f"Found preferred audio id: {stream['id']}", self, "I")
											audio = stream
											selectedAudioOffset = audioOffset
									except Exception as e:
										printl(f"Error: {e}", self, "D")

								elif stream['streamType'] == '3':  # subtitle
									subOffset += 1
									try:
										if stream['key']:
											printl(f"Found external subtitles id : {stream['id']}", self, "I")
											if stream.get("selected") == "1" or not external:
												external = stream
												external['key'] = f"{self.http}://{server}{external['key']}"
									except Exception as e:
										printl(f"Error: {e} maybe we are embedded?", self, "D")
										try:
											if stream['selected'] == "1":
												printl(f"Found preferred subtitles id : {stream['id']}", self, "I")
												subCount += 1
												subtitle = stream
												selectedSubOffset = subOffset
										except Exception as e:
											printl(f"even not embedded ...: {e}", self, "D")

											#mh : try 'default' instead
											try:
												if stream['default'] == "1":
													printl(f"Found default subtitles id : {stream['id']}", self, "I")
													subCount += 1
													subtitle = stream
													selectedSubOffset = subOffset
											except Exception as e:
												printl(f"even not embedded (2)...: {e}", self, "D")

											if selectedSubOffset == subOffset:
												try:
													self.selectedSubtitle = {'id': stream['id'],
																		'index': stream['index'],
																		'language': stream['language'],
																		'languageCode': stream['languageCode'],
																		'format': stream['codec'],
																		'partid': partId
																		}
													printl(f"mh: default selectedSubtitle={self.selectedSubtitle}", self, "D")

													printl(f"mh: stream.forced={stream['forced']}", self, "D")
													printl(f"mh: g_serverConfig.useForcedSubtitles={self.g_serverConfig.useForcedSubtitles.value}", self, "D")

													if self.g_serverConfig.useForcedSubtitles.value:
														if stream['forced'] == '1':
															printl("mh: setting forced g_SelectedEmbeddedSubtitleData", self, "D")
															self.g_SelectedEmbeddedSubtitleData = self.selectedSubtitle

												except Exception as e:
													printl(f"mh: error setting selectedSubtitle: {e}", self, "D")

						else:
								printl("Stream selection is set OFF", self, "I")

			streamData = {'contents': contents,
						'audio': audio,
						'audioCount': audioCount,
						'subtitle': subtitle,
						'subCount': subCount,
						'external': external,
						'parts': parts,
						'partsCount': partsCount,
						'videoData': videoData,
						'mediaData': mediaData,
						'subOffset': selectedSubOffset,
						'audioOffset': selectedAudioOffset}

			printl(f"streamData = {streamData}", self, "D")
			printl("", self, "C")
			return streamData

	#========================================================================
	# mh
	#========================================================================

	def getSelectedEmbeddedSubtitleData(self):
		return self.g_SelectedEmbeddedSubtitleData

	#========================================================================
	#
	#========================================================================

	def setSelectedVersion(self, mediaIndex):
		printl(f"selected version mediaIndex: {mediaIndex}", self, "D")
		self.g_selectedMediaIndex = mediaIndex

	#========================================================================
	#
	#========================================================================
	def getMediaOptionsToPlay(self, myId, vids, override=False, myType="Video", loadExtraData=False):
		printl("", self, "S")
		self.g_selectedMediaIndex = None  # a new item starts unselected

		self.getTranscodeSettings(override)
		self.server = self.getServerFromURL(vids)
		self.streams = self.getAudioSubtitlesMedia(self.server, myId, myType, loadExtraData)

		parts = self.streams['parts']
		if not loadExtraData and len(parts) > 1:
			ranges = [part[8] if len(part) > 8 else "" for part in parts]
			if any(ranges) and not all(ranges) and not boxSupportsHdr():
				# a box without HDR cannot show an HDR version right (black,
				# when the server does not tone-map), and the dialog opens on
				# the first entry: SDR first. The choice still travels by each
				# version's own mediaIndex ([7]), not by its place in this list
				parts.sort(key=lambda part: 1 if (len(part) > 8 and part[8]) else 0)

		printl(f"partsCount: {self.streams['partsCount']}", self, "D")
		printl(f"parts: {self.streams['parts']}", self, "D")
		printl(f"server: {self.streams}", self, "D")

		printl("", self, "C")
		return self.streams['partsCount'], self.streams['parts'], self.server

	#========================================================================
	#
	#========================================================================
	def playLibraryMedia(self, myId, url, isExtraData=False):
		printl("", self, "S")

		printl(f"playLibraryMediaUrl: {url}", self, "D")

		printl(f"server: {self.server}", self, "D")

		if url is None:
			return

		# normally mediaType() already opened one for this media
		if not self.g_playSessionID:
			self.g_playSessionID = newPlaybackId()

		protocol = url.split(':', 1)[0]

		# set standard playurl
		playurl = url
		soundOnly = subtitleFile = False

		foundForcedSubs = False
		subtitleFileTemp = None

		#alter playurl if needed
		if protocol == "file":
			printl("We are playing a local file", self, "D")
			playurl = url.split(':', 1)[1]

			if self.g_serverConfig.srtRenamingForDirectLocal.value:
				myFile = url.split('/')[-1]
				myFileWoExtension = myFile[:-4]
				extension = myFile[-3:]
				path = playurl[:-len(myFile)]
				language = self.g_serverConfig.subtitlesLanguage.value

				printl(f"path {path}", self, "D")
				printl(f"myFileWoExtension {myFileWoExtension}", self, "D")
				printl(f"extension {extension}", self, "D")
				printl(f"myFile {myFile}", self, "D")

				if self.g_setSubtitleById_None is True:
					printl(f"mh: skipping external forced subs check becase g_setSubtitleById_None={self.g_setSubtitleById_None}", self, "D")
				else:
					#mh: look for forced subs
					subtitleFileOrig = f"{path}{myFileWoExtension}.{language}.forced.srt"
					foundForcedSubs = fileExists(subtitleFileOrig)
					printl(f"mh: external foundForcedSubs={foundForcedSubs}", self, "D")
					if not foundForcedSubs:
					#
						subtitleFileOrig = f"{path}{myFileWoExtension}.{language}.srt"

					#check if there is a srt file with specific language
					if fileExists(subtitleFileOrig):

						subtitleFileTemp = f"{path}{myFileWoExtension}.srt"
						if foundForcedSubs:
							printl(f"copying forced srt to subtitleFileTemp {subtitleFileTemp}", self, "D")
							copyfile(subtitleFileOrig, subtitleFileTemp)
						else:
							printl(f"copying srt to subtitleFileTemp {subtitleFileTemp}", self, "D")
							copyfile(subtitleFileOrig, subtitleFileTemp)
					else:
						printl(f"unable to find the following subtitle file ... {subtitleFileOrig}", self, "D")

		elif protocol in ("http", "https"):
			printl("We are playing a stream", self, "I")
			if self.g_transcode == "true":
				printl("We will be transcoding the stream", self, "I")
				playurl = self.transcode(myId, url)
			else:
				# the address of the title, before the subtitles are asked for
				soundOnly = not isExtraData and self.isSoundToConvert()
				if soundOnly:
					printl("The server converts the sound", self, "I")
					playurl = self.transcode(myId, url, soundOnly=True)
				else:
					printl("We will be playing raw stream", self, "I")
					# token as URL parameter, and never crash on a missing one
					playurl = self.appendTokenToUrl(url, self.server)
				if not isExtraData:
					subtitleFile = self.getSelectedSubtitleFile()

		try:
			resume = int(int(self.streams['videoData']['viewOffset']))
		except Exception:
			resume = 0

		printl(f"Resume has been set to {resume}", self, "I")

		result = 1

		if resume > 0:

			if result == -1:
				printl("", self, "C")
				return

		if not (self.g_transcode == "true"):
			self.setAudioSubtitles(self.streams)

		# multiuser works only if the server is compatible
		self.setServerDetails()

		printl(f"multiUserServer (version): {self.g_multiUser}({self.g_serverVersion})", self, "D")

		printl(f"PLAYURL => {playurl}", self, "I")
		printl(f"RESUME => {resume}", self, "I")
		printl("", self, "C")

		printl(f"mh: isExtraData={isExtraData}", self, "D")

		# local files never touch the server, so they get no session
		if protocol != "file":
			playurl = self.appendSessionToUrl(playurl)
			if subtitleFile:  # the last part, the players take all that follows for the file
				playurl = f"{playurl}&suburi={subtitleFile}"

		playerData = {}
		playerData["playUrl"] = playurl
		playerData["resumeStamp"] = resume
		playerData["server"] = self.server
		playerData["id"] = myId
		playerData["playSessionID"] = self.g_playSessionID
		playerData["multiUserServer"] = self.g_multiUser
		playerData["playbackType"] = "1" if soundOnly else self.serverConfig_playbackType
		playerData["connectionType"] = self.serverConfig_connectionType
		playerData["localAuth"] = self.serverConfig_localAuth
		playerData["transcodingSession"] = self.g_playSessionID or self.g_sessionID
		playerData["videoData"] = self.streams['videoData']
		playerData["mediaData"] = self.streams['mediaData']

		playerData["usingExtForcedSubs"] = False

		if not isExtraData:
			playerData["fallback"] = self.fallback
			playerData["locations"] = self.locations
			playerData["currentFile"] = self.currentFile
			playerData["subtitleFileTemp"] = subtitleFileTemp

			printl(f"mh: foundForcedSubs={foundForcedSubs}", self, "D")
			if foundForcedSubs:
				printl("mh: using found forced temp subtitle file: ", str(subtitleFileTemp), self, "D")
				playerData["subtitleFileTemp"] = subtitleFileTemp
				playerData["usingExtForcedSubs"] = True
			elif subtitleFileTemp is not None:
				printl("mh: using found temp subtitle file", self, "D")
				playerData["subtitleFileTemp"] = subtitleFileTemp
			printl(f"mh: subtitleFileTemp={subtitleFileTemp}", self, "D")

		playerData["universalTranscoder"] = soundOnly or self.g_serverConfig.universalTranscoder.value

		printl(f"mh: playerData={playerData}", self, "D")

		return playerData

	#===========================================================================
	#
	#===========================================================================
	def setAudioSubtitles(self, stream):
		printl("", self, "S")

		#mh : DO NOT UNDERSTAND!!! this function claims to set stuff but seems to do fuck all other than trace claims that it does!

		if stream['contents'] == "type":
			printl("No streams to process.", self, "I")

			if self.g_streamControl == "3":
				printl("All subs disabled", self, "I")

			printl("", self, "C")
			return True

		if self.g_streamControl == "1" or self.g_streamControl == "2":
			audio = stream['audio']
			printl("Attempting to set Audio Stream", self, "I")
			#Audio Stream first
			if stream['audioCount'] == 1:
				printl("Only one audio stream present - will leave as default", self, "I")
			elif stream['audioCount'] > 1:
				printl("Multiple audio stream. Attempting to set to local language", self, "I")
				try:
					if audio['selected'] == "1":
						printl(f"Found preferred language at index {stream['audioOffset']}", self, "I")
						printl("Audio set", self, "I")
				except Exception:
					pass

		#Try and set embedded subtitles
		if self.g_streamControl == "1":
			subtitle = stream['subtitle']
			printl("Attempting to set subtitle Stream", self, "I")
			try:
				if stream['subCount'] > 0 and subtitle['languageCode']:
					printl("Found embedded subtitle for local language", self, "I")
					printl("Enabling embedded subtitles", self, "I")
					printl("", self, "C")
					return True
				else:
					printl("No embedded subtitles to set", self, "I")
			except Exception:
				printl("Unable to set subtitles", self, "I")

		if self.g_streamControl == "1" or self.g_streamControl == "2":
			external = stream['external']
			printl("Attempting to set external subtitle stream", self, "I")

			try:
				if external:
					printl(f"mh: external={external}", self, "D")

					try:
						printl(f"External of type [{external['codec']}]", self, "I")
						if external['codec'] == "idx" or external['codec'] == "sub":
							#printl("mh: 111", self , "D")
							printl("Skipping IDX/SUB pair - not supported yet", self, "I")
						else:
							#printl("mh: 222", self , "D")
							printl("mh: setting external", self, "D")
							printl("", self, "C")
							return True
					except Exception:
						#printl("mh: 333", self , "D")
						pass
				else:
					printl("No external subtitles available. Will turn off subs", self, "I")
			except Exception:
				printl("No External subs to set", self, "I")

		printl("", self, "C")
		return False

	#===============================================================================
	#
	#===============================================================================
	def getXmlTreeFromPlex(self, url, requestType="GET", token=None):
		"""
		Connect to the my.plexapp.com service and get an XML pages
		A seperate function is required as interfacing into plex.tv
		is slightly different than getting a standard URL
		@input: url to get, whether we need a new token, whether to display on screen err
		@param token: ask as the user of this token and not as the current one
		@return: an xml page as string or false
		"""
		printl("", self, "S")
		printl(f"url = {PLEXTV_SERVER}{url}", self, "D")

		if token is None:
			self.signIn(again=True)

			if self.needsSignIn:
				# nobody answered, and there is nothing to ask without a token
				printl("", self, "C")
				return False

		myplex_header = getPlexHeader(self.g_sessionID)
		myplex_header['X-Plex-Token'] = str(self.serverConfig_myplexToken if token is None else token)

		# talking to plex.tv over HTTPS can fail or be flaky: plex.tv is a
		# round-robin of AWS IPs and some may be unreachable from a given
		# network. A short per-attempt timeout keeps the UI responsive when
		# plex.tv is down (HTTPSConnection already tries every resolved IP
		# within one attempt, so a single retry is enough for a transient
		# hiccup); never let a failure crash the plugin - report it instead.
		response = None
		lastException = None
		for attempt in range(2):
			try:
				conn = HTTPSConnection(PLEXTV_SERVER, timeout=8, port=443, context=getSslContext(PLEXTV_SERVER))
				conn.request(url=url, method=requestType, headers=myplex_header)
				data = conn.getresponse()
				response = data.read()
				break
			except (ssl.SSLError, socket.error) as e:
				lastException = e
				printl("plex.tv attempt %d failed: %s" % (attempt + 1, str(e)), self, "W")
				try:
					conn.close()
				except Exception:
					pass
			except Exception as e:
				lastException = e
				printl(f"plex.tv unexpected error: {e}", self, "W")
				break

		if response is None:
			self.lastError = _("Could not reach plex.tv:\n%s\n\nTip: use an IP connection with an Access Token instead.") % str(lastException)
			printl("", self, "C")
			return False

		response = response.decode("UTF-8")
		printl(f"response: {response}", self, "D")

		try:
			tree = etree.fromstring(response)
		except Exception:
			self.lastError = f"no xml as response: {response}"

			printl("", self, "C")
			return False

		printl("", self, "C")
		return tree

	#===============================================================================
	#
	#===============================================================================
	def getXmlTreeFromUrl(self, url):
		printl("", self, "S")
		#Get the URL and server name. Get the XML and parse

		html = self.doRequest(url)

		try:
			tree = etree.fromstring(html)

			printl("", self, "C")
			return tree
		except Exception as e:
			printl(f"no parseable xml payload from {url}", self, "W")
			printl(f"parse error: {e}", self, "D")
			try:
				printl(f"payload was: {repr(html)[:300]}", self, "D")
			except Exception:
				pass

			printl("", self, "C")
			return self.getFakeXml()

	#===============================================================================
	#
	#===============================================================================
	def getXmlTreeFromUrlPaged(self, url, pageSize=200, limit=None):
		"""
		Fetch a container page by page using the X-Plex-Container-Start/Size
		headers and merge all children into one tree. Servers that ignore
		paging (no totalSize in the answer) are handled with one request.

		@param limit: only the first ones, in one request
		"""
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		mergedTree = None
		start = 0
		pageSize = limit or pageSize

		while True:
			pagingHeaders = {
				"X-Plex-Container-Start": str(start),
				"X-Plex-Container-Size": str(pageSize),
			}
			html = self.doRequest(url, extraHeaders=pagingHeaders)

			try:
				tree = etree.fromstring(html)
			except Exception as e:
				printl("no parseable xml payload at offset %d from %s" % (start, str(url)), self, "W")
				printl(f"parse error: {e}", self, "D")
				break

			if mergedTree is None:
				mergedTree = tree
			else:
				mergedTree.extend(list(tree))

			pageItemCount = len(tree)
			totalSize = tree.get("totalSize")

			if limit or totalSize is None:
				# server ignored the paging headers and answered everything
				break

			start += pageSize

			if pageItemCount == 0 or start >= int(totalSize):
				break

		if mergedTree is None:
			printl("", self, "C")
			return self.getFakeXml()

		mergedTree.set("size", str(len(mergedTree)))

		printl("merged %d children" % len(mergedTree), self, "D")
		printl("", self, "C")
		return mergedTree

	#===============================================================================
	#
	#===============================================================================
	def getFakeXml(self):
		printl("", self, "S")

		xml = "<xml></xml>"
		tree = etree.fromstring(xml)

		printl("", self, "C")
		return tree

	#===============================================================================
	#
	#===============================================================================
	def sessionID(self):
		printl("", self, "S")

		printl("", self, "C")
		return self.g_sessionID
	#===============================================================================
	#
	#===============================================================================

	def getLastErrorMessage(self):
		printl("", self, "S")

		printl("", self, "C")
		# asked when nothing came: an answer without an error was an empty one
		return self.lastError or _("No data in this section!")

	#===============================================================================
	#
	#===============================================================================
	def getListFromTag(self, entry, tagName):
		#printl("", self, "S")
		tempList = []

		for child in entry:
			if child.tag == tagName:
				t = child.get('tag')
				t = t
				tempList.append(t)

		#printl("", self, "C")
		return tempList

	#=============================================================================
	#
	#=============================================================================
	def getImage(self, data, server, myType, transcode=True):
		"""
		Simply take a URL or path and determine how to format for images
		@ input: elementTree element, server name
		@ return formatted URL
		"""
		printl("", self, "S")
		printl(f"myType: {myType}", self, "D")

		image = data.get(myType, '').split('?t')[0]

		if image == '':
			printl("", self, "C")
			return ""

		elif image[0:4] == "http":
			printl("", self, "C")
			return image

		elif image[0] == '/':
			if transcode:
				printl("", self, "C")
				return self.photoTranscode(server, f"http://localhost:32400{image}")
			else:
				printl("", self, "C")
				return f"{self.http}://{server}{image}"

		else:
			printl("", self, "C")
			return ""

	#===========================================================================
	#
	#===========================================================================
	def photoTranscode(self, server, url, width=999, height=999):
		printl("", self, "S")

		transcode_url = None

		if width is not None and height is not None:
			transcode_url = f"{self.http}://{server}/photo/:/transcode?url={quote_plus(url)}&width={width}&height={height}"
			printl(f"transcode_url: {transcode_url}", self, "D")
		else:
			printl("unspecified width and height", self, "D")

		printl("", self, "C")
		return transcode_url

	#============================================================================
	#
	#============================================================================
	def watched(self, url):
		printl("", self, "S")

		if url.find("unscrobble") > 0:
			printl(f"Marking as unwatched with: {url}", self, "I")
		else:
			printl(f"Marking as watched with: {url}", self, "I")

		self.doRequest(url)

		printl("", self, "C")
		return

	#===============================================================================
	#
	#===============================================================================
	def deleteMedia(self, url):
		printl("", self, "S")
		printl(f"deleting media at: {url}", self, "I")

		return_value = True
		if return_value:
			printl("Deleting....")
			self.doRequest(url, myType="DELETE")

		printl("", self, "C")
		return True

	#===============================================================================
	#
	#===============================================================================
	def buildContextMenu(self, url, ratingKey, server):
		printl("", self, "S")

		context = {}

		#Initiate Library refresh
		refreshURL = url.replace("/all", "/refresh")
		libraryRefreshURL = refreshURL.split('?')[0]  # + self.get_aTokenForServer(server)
		context['libraryRefreshURL'] = libraryRefreshURL

		#Mark media unwatched
		unwatchedURL = f"{self.http}://{server}/:/unscrobble?key={ratingKey}&identifier=com.plexapp.plugins.library"
		context['unwatchURL'] = unwatchedURL

		#Mark media watched
		watchedURL = f"{self.http}://{server}/:/scrobble?key={ratingKey}&identifier=com.plexapp.plugins.library"
		context['watchedURL'] = watchedURL

		#Delete media from Library
		deleteURL = f"{self.http}://{server}/library/metadata/{ratingKey}"
		context['deleteURL'] = deleteURL

		printl("", self, "C")
		return context

#===============================================================================
# HELPER FUNCTIONS
#===============================================================================

	#===========================================================================
	#
	#===========================================================================
	def getUrlPathFormURL(self, url):
		printl("", self, "S")

		if url[0:4] == "http" or url[0:4] == "plex":
			printl("", self, "C")
			return f"/{'/'.join(url.split('/')[3:])}"
		else:
			printl("", self, "C")
			return f"/{'/'.join(url.split('/')[1:])}"

		#===========================================================================
	#
	#===========================================================================
	def getServerFromURL(self, url):
		"""
		Simply split the URL up and get the server portion, sans port
		@ input: url, woth or without protocol
		@ return: the URL server
		"""
		printl("", self, "S")
		printl(f"url: {url}", self, "D")

		if url[0:4] == "http" or url[0:4] == "plex":
			printl("", self, "C")
			return url.split('/')[2]
		else:
			printl("", self, "C")
			return url.split('/')[0]

	#============================================================================
	#
	#============================================================================
	def getLinkURL(self, url, pathData, server):
		"""
		Investigate the passed URL and determine what is required to
		turn it into a usable URL
		@ input: url, XML data and PM server address
		@ return: Usable http URL
		"""
		printl("", self, "S")

		path = pathData.get('key', '')
		printl(f"Path is {path}", self, "I")

		if path == '':
			printl("Empty Path", self, "I")
			printl("", self, "C")
			return

		#If key starts with http, then return it
		if path[0:4] == "http":
			printl("Detected http link", self, "I")
			printl("", self, "C")
			return path

		#If key starts with a / then prefix with server address
		elif path[0] == '/':
			printl("Detected base path link", self, "I")
			printl("", self, "C")
			return f"{self.http}://{server}{path}"

		#If key starts with plex:// then it requires transcoding
		elif path[0:5] == "plex:":
			printl("Detected plex link", self, "I")
			components = path.split('&')
			for i in components:
				if 'prefix=' in i:
					del components[components.index(i)]
					break
			if pathData.get('identifier', None):
				components.append(f"identifier={pathData['identifier']}")

			path = '&'.join(components)
			printl("", self, "C")
			return f"plex://{server}/{'/'.join(path.split('/')[3:])}"

		#Any thing else is assumed to be a relative path and is built on existing url
		else:
			printl("Detected relative link", self, "I")
			printl("", self, "C")
			return f"{url}/{path}"

#===============================================================================
# GETTER FUNCTIONS
#===============================================================================

	#===============================================================================
	#
	#===============================================================================
	def getTranscodeSettings(self, override=False):
		printl("", self, "S")

		if override is True:
			printl("Transcode override. Will play media with addon transcoding settings", self, "I")
			self.g_transcode = "true"

		if self.g_transcode == "true":

			printl("We are set to Transcode, overriding stream selection", self, "I")

			printl(f"Transcode quality is {self.serverConfig_quality}", self, "I")
			protocols = "protocols=http-video;"
			videoDecoders = "videoDecoders=mpeg2video{profile:high&resolution:1080&level:51},mpeg4{profile:high&resolution:1080&level:51},mpeg1video{profile:high&resolution:1080&level:51},mp4{profile:high&resolution:1080&level:51},h264{profile:high&resolution:1080&level:51}"
			#dts is not running for some reason
			audioDecoders = "audioDecoders=mp3,aac"

			self.g_capability = quote_plus(f"{protocols};{videoDecoders};{audioDecoders}")

			printl(f"Plex Client Capability = {self.g_capability}", self, "I")

			printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def get_hTokenForServer(self, server):
		printl("", self, "S")

		printl("", self, "C")
		try:
			return self.g_myplex_accessTokenDict[server]["hToken"]
		except Exception:
			revokeCacheFiles()
			return None

	#===========================================================================
	#
	#===========================================================================
	def get_aTokenForServer(self, server):
		printl("", self, "S")

		printl("", self, "C")
		try:
			return self.g_myplex_accessTokenDict[server]["aToken"]
		except Exception:
			revokeCacheFiles()
			return None

	#===========================================================================
	#
	#===========================================================================
	def get_rawTokenForServer(self, server):
		try:
			return self.g_myplex_accessTokenDict[server].get("rawToken")
		except Exception:
			return None

	#===========================================================================
	#
	#===========================================================================
	def appendTokenToUrl(self, url, server=None):
		"""
		Append X-Plex-Token to a playback URL (idempotent). Media players
		fetch these URLs without our auth headers, so the token has to be
		part of the URL itself.
		"""
		if not url:
			return url

		if "X-Plex-Token=" in url:
			return url

		if server is None:
			server = self.getServerFromURL(url)

		token = self.get_rawTokenForServer(server)
		if not token:
			return url

		separator = "&" if "?" in url else "?"
		return f"{url}{separator}X-Plex-Token={token}"

	#===========================================================================
	#
	#===========================================================================
	def appendSessionToUrl(self, url):
		"""Append X-Plex-Session-Identifier to a playback URL (idempotent).

		The media player fetches the URL on its own, without our headers,
		so this has to travel in the URL for the server to recognise the
		stream as part of the session the timeline reports talk about.
		"""
		if not url or not self.g_playSessionID:
			return url

		if "X-Plex-Session-Identifier=" in url:
			return url

		separator = "&" if "?" in url else "?"
		return f"{url}{separator}X-Plex-Session-Identifier={self.g_playSessionID}"

	#===========================================================================
	#
	#===========================================================================
	def get_uTokenForServer(self, server):
		printl("", self, "S")

		printl("", self, "C")
		try:
			return self.g_myplex_accessTokenDict[server]["uToken"]
		except Exception:
			revokeCacheFiles()
			return None

	#===========================================================================
	#
	#===========================================================================
	def getServerName(self):
		printl("", self, "S")

		printl("", self, "C")
		return self.serverConfig_Name

	#===========================================================================
	#
	#===========================================================================
	def setServerDetails(self):
		printl("", self, "S")

		url = self.getServerFromURL(self.g_currentServer)
		xml = self.doRequest(url)

		printl(f"xml: {xml}", self, "D")

		try:
			tree = etree.fromstring(xml)
			self.g_serverVersion = str(tree.get("version").split('-')[0])
			self.g_multiUser = str(tree.get("multiuser")) == "1"
		except Exception as e:
			# an unreachable server root must not crash playback
			printl(f"could not read server details: {e}", self, "W")
			self.g_multiUser = False
			if not self.g_serverVersion:
				self.g_serverVersion = "unknown"

		printl(f"self.g_serverVersion: {self.g_serverVersion}", self, "D")
		printl(f"self.g_multiUser: {self.g_multiUser}", self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getUniversalTranscoderSettings(self):
		printl("", self, "S")

		if self.getTranscodeVideoCodec() == "hevc":
			videoQuality, videoResolution, maxVideoBitrate = self.getHevcTranscoderSettings()
			printl("", self, "C")
			return videoQuality, videoResolution, maxVideoBitrate

		quality = int(self.g_serverConfig.uniQuality.value)

		if quality == 0:
			#420x240, 320kbps
			videoResolution = "420x240"
			maxVideoBitrate = "320"
			videoQuality = "30"
		elif quality == 1:
			#576x320, 720 kbps
			videoResolution = "576x320"
			maxVideoBitrate = "720"
			videoQuality = "40"
		elif quality == 2:
			#720x480, 1,5mbps
			videoResolution = "720x480"
			maxVideoBitrate = "1500"
			videoQuality = "60"
		elif quality == 3:
			#1024x768, 2mbps
			videoResolution = "1024x768"
			maxVideoBitrate = "2000"
			videoQuality = "60"
		elif quality == 4:
			#1280x720, 3mbps
			videoResolution = "1280x720"
			maxVideoBitrate = "3000"
			videoQuality = "75"
		elif quality == 5:
			#1280x720, 4mbps
			videoResolution = "1280x720"
			maxVideoBitrate = "4000"
			videoQuality = "100"
		elif quality == 6:
			#1920x1080, 8mbps
			videoResolution = "1920x1080"
			maxVideoBitrate = "8000"
			videoQuality = "60"
		elif quality == 7:
			#1920x1080, 10mbps
			videoResolution = "1920x1080"
			maxVideoBitrate = "10000"
			videoQuality = "75"
		elif quality == 8:
			#1920x1080, 12mbps
			videoResolution = "1920x1080"
			maxVideoBitrate = "12000"
			videoQuality = "90"
		elif quality == 9:
			#1920x1080, 20mbps
			videoResolution = "1920x1080"
			maxVideoBitrate = "20000"
			videoQuality = "100"
		else:
			#1920x1080, 20mbps
			videoResolution = "no settings"
			maxVideoBitrate = "no settings"
			videoQuality = "no settings"

		printl("", self, "C")
		return videoQuality, videoResolution, maxVideoBitrate

	#===========================================================================
	#
	#===========================================================================
	def getHevcTranscoderSettings(self):
		"""Quality ladder for hevc output: (resolution, kbps, videoQuality).

		Same bitrates as the h264 ladder, but each step asks for a bigger
		frame - hevc carries at 3 Mbps roughly what h264 needs 5 for, so the
		efficiency is spent on resolution rather than on bandwidth, and the
		last step goes past the 1080p ceiling of the h264 ladder.

		It stops at 1440p on purpose. Measured against a 1.43 server: asking
		2560x1440 of a 3840x2072 source really delivered 2558x1380, while
		asking 3840x2160 came back downscaled to 1920x1036 - the server will
		not encode 2160p, so offering it would only promise what it cannot
		deliver.
		"""
		ladder = [
			("568x320", "320", "30"),
			("720x480", "720", "40"),
			("1280x720", "1500", "60"),
			("1280x720", "2000", "60"),
			("1920x1080", "3000", "75"),
			("1920x1080", "4000", "80"),
			("2560x1440", "8000", "90"),
		]

		try:
			quality = int(self.g_serverConfig.uniQualityHevc.value)
		except (AttributeError, ValueError):
			# a server entry written by an older version has no hevc ladder
			quality = -1

		if quality < 0 or quality >= len(ladder):
			printl("no hevc quality setting, falling back to 1080p", self, "W")
			quality = 4

		videoResolution, maxVideoBitrate, videoQuality = ladder[quality]
		printl(f"hevc quality {quality}: {videoResolution} @ {maxVideoBitrate} kbps", self, "I")

		return videoQuality, videoResolution, maxVideoBitrate

	#===========================================================================
	#
	#===========================================================================
	def getTranscodeVideoCodec(self):
		"""Output codec chosen for this server, h264 when unset."""
		codec = getattr(self.g_serverConfig, "transcodeVideoCodec", None)

		return codec.value if codec is not None else "h264"

	#===========================================================================
	#
	#===========================================================================
	def getTranscodeProfileExtra(self):
		"""Client-profile directive asking the PMS to encode to HEVC.

		Plex has no videoCodec URL parameter - the output codec is negotiated
		through the client profile, so this goes out as X-Plex-Client-Profile-
		Extra on the request that starts the session. `protocol=` is
		mandatory: without it the server drops the directive ("ClientProfile
		Extra: missing protocol parameter") and quietly encodes H.264.

		Returns None for H.264, i.e. leave the server's own profile alone.
		"""
		if self.getTranscodeVideoCodec() != "hevc":
			return None

		return "append-transcode-target-codec(type=videoProfile&context=streaming&protocol=hls&videoCodec=hevc)"

	#=============================================================================
	#
	#=============================================================================
	def isSoundToConvert(self):
		"""The receiver plays the file, but its sound only on an AV receiver that takes DTS or TrueHD."""
		convertSound = getattr(self.g_serverConfig, "convertSound", None)
		if convertSound is None or not convertSound.value:
			return False
		codecs = self.streams["mediaData"].get("audioCodecs", [])
		version = self.g_selectedMediaIndex or 0
		codec = codecs[version] if version < len(codecs) else ""
		return codec.lower() in SOUND_TO_CONVERT

	#===========================================================================
	#
	#===========================================================================
	def getSelectedSubtitleFile(self):
		"""
		Subtitles that are a file of their own on the server are not in the
		stream: the player gets them next to it.

		@return: the address of the local copy for the player, or None
		"""
		stream = self.streams["external"]
		extension = (stream.get("codec") or stream.get("format") or "").lower()
		result = None
		if stream.get("selected") == "1" and extension in ("srt", "ass", "ssa", "vtt"):
			language = "".join(x for x in stream.get("languageCode", "") if x.isalpha()) or "und"
			target = join(config.plugins.dreamplex.playerTempPath.value, f"dreamplex_subtitle.{language}.{extension}")
			data = self.doRequest(f"{stream['key']}?encoding=utf-8")
			if data:
				try:
					with open(target, "wb") as subtitleFile:
						subtitleFile.write(data)
					result = f"file://{target}"
				except OSError as e:
					printl(f"subtitles can not be saved: {e}", self, "W")
		return result

	#===========================================================================
	#
	#===========================================================================
	def transcode(self, myID, url, soundOnly=False):
		printl("", self, "S")
		server = self.getServerFromURL(url)

		#Check for plex.tv user, which we need to alter to a master server
		if 'plexapp.com' in url:
			server = self.g_currentServer

		printl(f"Using preferred transcoding server: {server}", self, "I")

		filename = '/'.join(url.split('/')[3:])

		# the transcode has to run under the same id the timeline reports
		# talk about, otherwise the server sees a stream under one identity
		# and progress under another, and shows neither in its dashboard.
		# Upstream used the client uuid here, which never changes, so every
		# playback of the whole session shared one transcode id
		session = self.g_playSessionID or self.g_sessionID

		transcode = []
		if soundOnly or self.g_serverConfig.universalTranscoder.value:
			videoQuality, videoResolution, maxVideoBitrate = self.getUniversalTranscoderSettings()
			if soundOnly:
				videoQuality, videoResolution, maxVideoBitrate = "100", "3840x2160", "200000"
			printl("Setting up HTTP Stream with universal transcoder", self, "I")
			streamPath = "video/:/transcode/universal"
			streamFile = 'start.m3u8'
			transcode.append(f"path={quote_plus('http://127.0.0.1:32400')}{quote_plus(self.urlPath.split('?')[0])}")
			transcode.append(f"session={session}")
			transcode.append("protocol=hls")
			transcode.append("offset=0")
			transcode.append("3g=0")
			transcode.append("directPlay=0")
			transcode.append(f"directStream={int(soundOnly)}")  # 1 leaves the picture as it is
			transcode.append(f"videoQuality={videoQuality}")
			transcode.append(f"videoResolution={videoResolution}")
			transcode.append(f"maxVideoBitrate={maxVideoBitrate}")
			transcode.append("subtitleSize=100")
			transcode.append("audioBoost=100")
			transcode.append("waitForSegments=1")

			# without mediaIndex the PMS transcodes the FIRST version of the
			# item no matter which one was chosen in the dialog
			if self.g_selectedMediaIndex is not None:
				transcode.append(f"mediaIndex={self.g_selectedMediaIndex}")
				transcode.append("partIndex=0")
		else:
			printl("Setting up HTTP Stream", self, "I")
			streamPath = "video/:/transcode/segmented"
			streamFile = 'start.m3u8'
			transcode.append("identifier=com.plexapp.plugins.library")
			transcode.append(f"ratingKey={myID}")
			transcode.append("offset=0")
			transcode.append("quality=%d" % int(self.serverConfig_quality))
			transcode.append(f"session={session}")
			transcode.append("secondsPerSegment=%d" % int(self.g_segments))
			transcode.append(f"url={quote_plus('http://127.0.0.1:32400/')}{quote_plus(filename)}")
			transcode.append(f"key={quote_plus('http://127.0.0.1:32400/library/metadata/')}{myID}")
			transcode.append("3g=0")
			transcode.append("httpCookies=")
			transcode.append("userAgent=")

		streamParams = f"{streamPath}/{streamFile}?{'&'.join(transcode)}"
		streamURL = f"{self.http}://{server}/{streamParams}"
		printl(f"Encoded HTTP Stream URL: {streamURL}", self, "I")

		# prefetch the master playlist: the PMS spins up the transcode
		# session and answers with the media playlist location(s)
		req = Request(self.appendTokenToUrl(streamURL, server), headers=getPlexHeader(self.g_sessionID))
		if self.g_capability:
			req.add_header('X-Plex-Client-Capabilities', self.g_capability)

		# this request is what opens the transcode: carrying the session id
		# is what lets the server file it under the playback the timeline
		# reports are about, instead of an anonymous transcode
		if self.g_playSessionID:
			req.add_header("X-Plex-Session-Identifier", str(self.g_playSessionID))

		# ask for HEVC when the user enabled it: this request is the one that
		# spins the session up, so the profile has to travel with it
		profileExtra = SOUND_ONLY_PROFILE if soundOnly else self.getTranscodeProfileExtra()
		if profileExtra:
			printl(f"profile for the transcoder: {profileExtra}", self, "I")
			req.add_header("X-Plex-Client-Profile-Name", "generic")
			req.add_header("X-Plex-Client-Profile-Extra", profileExtra)

		rawToken = self.get_rawTokenForServer(server)
		if rawToken:
			req.add_header("X-Plex-Token", rawToken)

		urls = []
		try:
			resp = urlopen(req, timeout=30, context=getSslContext(server))
			try:
				payload = resp.read()
			finally:
				resp.close()

			# the response is bytes on Python 3: decode before iterating,
			# otherwise the '#' comparison and the string formatting below
			# silently corrupt the URL (b'...' fragments)
			for line in payload.decode("utf-8", "replace").splitlines():
				line = line.strip()
				if not line or line.startswith('#'):
					continue

				if line.startswith("http"):
					absoluteUrl = line
				else:
					absoluteUrl = f"{self.http}://{server}/{streamPath}/{line}"

				urls.append(absoluteUrl)
				printl(f"Got: {absoluteUrl}", self, "I")

		except Exception as e:
			printl(f"master playlist prefetch failed: {e}", self, "W")

		if urls:
			fullURL = urls.pop()
		else:
			# hand the master playlist itself to the player;
			# GStreamer's hlsdemux resolves it on its own
			fullURL = streamURL

		fullURL = self.appendTokenToUrl(fullURL, server)

		printl(f"Transcoded media location URL {fullURL}", self, "I")

		printl("", self, "C")
		return fullURL

#===============================================================================
# HELPER
#===============================================================================

	#===============================================================================
	#
	#===============================================================================
	def getFullListEntry(self, entryData, url, viewState=None, isDirectory=False):
		printl("", self, "S")

		# TODO check after some time if we can delete this
		# if not isDirectory and "ratingKey" in entryData:
		# 	# build specific context menu entries
		# 	contextMenu = self.buildContextMenu(url, entryData['ratingKey'], entryData['server'])
		# else:
		# 	# directories have no contextMenu
		# 	contextMenu = None

		if "ratingKey" in entryData:
			contextMenu = self.buildContextMenu(url, entryData['ratingKey'], entryData['server'])
		else:
			contextMenu = None

		# build url for content
		nextUrl = f"{self.http}://{entryData['server']}{entryData['key']}"

		title = entryData.get('title', 'no Title')
		title = title
		content = title, entryData, contextMenu, viewState, nextUrl

		printl("", self, "C")
		return content

	#===========================================================================
	#
	#===========================================================================
	def getViewStateForShowEntry(self, entryData):
		printl("", self, "S")

		# modern PMS omits the counters on some answers
		if "viewedLeafCount" not in entryData or "leafCount" not in entryData:
			printl("", self, "C")
			return "unseen"

		# lets add this for another filter
		if int(entryData["viewedLeafCount"]) == int(entryData["leafCount"]):
			viewState = "seen"

		elif int(entryData["viewedLeafCount"]) > 0:
			viewState = "started"

		else:
			viewState = "unseen"

		printl("", self, "C")
		return viewState

	#===============================================================================
	#
	#===============================================================================
	def getViewStatefromViewCount(self, entryData):
		printl("", self, "S")

		# because it could be that this tags are not existing we write them via get to set them to zero if they dont
		viewCount = int(entryData.get('viewCount', 0))
		viewOffset = int(entryData.get('viewOffset', 0))

		if viewCount > 0:
			viewState = "seen"

		elif viewCount >= 0 and viewOffset > 0:
			viewState = "started"

		else:
			viewState = "unseen"

		printl("", self, "C")
		return viewState

	#===============================================================================
	#
	#===============================================================================
	def getServerConfig(self):
		printl("", self, "S")

		printl("", self, "C")
		return self.g_serverConfig
