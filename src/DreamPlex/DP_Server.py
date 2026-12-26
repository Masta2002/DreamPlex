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
from os.path import isfile, join

from enigma import eTimer

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Sources.StaticText import StaticText
from Components.Sources.List import List
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.config import config, getConfigListEntry, configfile, ConfigBoolean, ConfigSelection
from Components.Input import Input

from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Screens.InputBox import InputBox
from Screens.Screen import Screen

from .__common__ import fireAndForget, getXmlContent, printl2 as printl, runInThread, writeXmlContent
from . import _  # _ is translation
from .DP_Config import initServerEntryConfig

from .DP_PlexLibrary import PlexLibrary
from .DP_Mappings import DPS_Mappings
from .DP_SignIn import DPS_SignIn
from .DP_Users import DPS_Users
from .DP_Syncer import DPS_Syncer
from .DPH_PlexGdm import PlexGdm
from .DPH_ScreenHelper import DPH_PlexScreen, DPH_SettingsGroups
from .DP_ViewFactory import getGuiElements
from .DPH_Singleton import Singleton

# how many one-second polls to wait for the GDM search before giving up, so a
# silent network cannot leave the timer running for ever
GDM_MAX_ATTEMPTS = 10


class DPS_Server(Screen, DPH_PlexScreen):

	gdmTimer = None
	gdmClient = None
	gdmAttempts = 0

	def __init__(self, session, what=None):
		Screen.__init__(self, session)
		DPH_PlexScreen.__init__(self)

		self.guiElements = getGuiElements()

		self.setTitle(_("System Server"))

		self["entryList"] = List(self.builEntryList(), True)
		self["header"] = Label()
		self["columnHeader"] = Label()

		self["btn_redText"] = Label()
		self["btn_red"] = Pixmap()

		self["btn_greenText"] = Label()
		self["btn_green"] = Pixmap()

		self["btn_yellowText"] = Label()
		self["btn_yellow"] = Pixmap()

		self["btn_blueText"] = Label()
		self["btn_blue"] = Pixmap()

		self["actions"] = ActionMap(["WizardActions", "MenuActions", "ShortcutActions"],
			{
				"ok": self.keyOk,
				"back": self.keyClose,
				"red": self.keyRed,
				"yellow": self.keyYellow,
				"green": self.keyGreen,
				"blue": self.keyBlue,
				}, -1)
		self.what = what

		self.onLayoutFinish.append(self.finishLayout)
		self.onClose.append(self.stopDiscovery)

	def finishLayout(self):
		# first we set the pics for buttons
		self.setColorFunctionIcons()

		self["header"].setText(_("Server List:"))

		if self.skinResolution != "HD":  # FHD is used for FULL HD Boxes with new framebuffer
			self["columnHeader"].setText(_("Name                                         IP/plex.tv                                            Port/Email                                        Active"))
		else:
			self["columnHeader"].setText(_("Name                                         IP/plex.tv                                 Port/Email                                  Active"))

		self["btn_redText"].setText(_("Delete"))
		self["btn_greenText"].setText(_("Add"))
		self["btn_yellowText"].setText(_("Sync Media"))
		self["btn_blueText"].setText(_("Discover"))

	def builEntryList(self):
		self.myEntryList = []

		for serverConfig in config.plugins.dreamplex.Entries:

			name = serverConfig.name.value

			if serverConfig.connectionType.value == "2":
				text1 = serverConfig.myplexUrl.value
				text2 = serverConfig.myplexUsername.value
			else:
				text1 = serverConfig.dns.value if serverConfig.connectionType.value == "1" else "%d.%d.%d.%d" % tuple(serverConfig.ip.value)
				text2 = "%d" % serverConfig.port.value

			active = _("yes") if serverConfig.state.value else _("no")

			self.myEntryList.append((name, text1, text2, active, serverConfig))

		return self.myEntryList

	def updateList(self):
		self["entryList"].setList(self.builEntryList())

	def getSelectedServer(self):
		entry = self["entryList"].getCurrent()  # None in an empty list
		return entry[4] if entry else None

	def keyClose(self):
		self.close(self.session, self.what, None)

	def keyGreen(self):
		self.session.openWithCallback(self.updateList, DPS_ServerConfig, None)

	def keyRed(self):
		if self.getSelectedServer() is not None:
			self.session.openWithCallback(self.deleteConfirm, MessageBox, _("Really delete this Server Entry?"))

	def useSelectedServerData(self, choice):
		if choice is not None:
			serverData = choice[1]
			self.session.openWithCallback(self.updateList, DPS_ServerConfig, None, serverData)

	def keyOk(self):
		serverConfig = self.getSelectedServer()
		if serverConfig is not None:
			self.session.openWithCallback(self.updateList, DPS_ServerConfig, serverConfig)

	def keyYellow(self):
		serverConfig = self.getSelectedServer()
		if serverConfig is not None:
			self.session.open(DPS_Syncer, "sync", serverConfig)

	def keyBlue(self):
		"""Discover servers on the LAN without freezing the GUI.

		This is an ActionMap callback, so it runs on the enigma2 main loop.
		It used to sit in a `while not discovery_complete: sleep(1)` loop,
		which blocks everything until the answer arrives - and forever if it
		never does. The wait is now a timer, with a cap so a silent GDM
		cannot leave it spinning.
		"""

		if self.gdmClient is not None:
			printl("still searching, leaving ...", self, "D")
			return

		self.gdmClient = PlexGdm()
		self.gdmClient.start_discovery(True)

		self.gdmAttempts = 0

		# reuse the timer object rather than replacing a live one
		if self.gdmTimer is None:
			self.gdmTimer = eTimer()
			self.gdmTimer.callback.append(self.checkDiscovery)

		self.gdmTimer.start(1000, False)

	def checkDiscovery(self):
		self.gdmAttempts += 1

		if not self.gdmClient.discovery_complete and self.gdmAttempts < GDM_MAX_ATTEMPTS:
			printl(f"waiting for results ({self.gdmAttempts}/{GDM_MAX_ATTEMPTS})", self, "D")
			return

		serverList = self.gdmClient.getServerList()
		printl(f"serverList: {serverList}", self, "D")
		self.stopDiscovery()

		if not serverList:
			self.session.open(MessageBox, _("No server answered the search."), MessageBox.TYPE_INFO, timeout=5)
			return

		menu = []
		for server in serverList:
			printl(f"server: {server}", self, "D")
			menu.append((f"{server.get('serverName')} ({server.get('server')}:{server.get('port')})", server,))

		printl(f"menu: {menu}", self, "D")
		self.session.openWithCallback(self.useSelectedServerData, ChoiceBox, title=_("Select server"), list=menu)

	def stopDiscovery(self):
		if self.gdmTimer is not None:
			self.gdmTimer.stop()
		if self.gdmClient is not None:
			fireAndForget(self.gdmClient.stop_discovery)  # waits for its thread, up to a second
			self.gdmClient = None

	def forgetServer(self, serverId):
		"""The network drives and the Home users of a deleted server. A new one can get the same id."""
		for name in ("mountMappings", "homeUsers"):
			location = join(config.plugins.dreamplex.configfolderpath.value, name)
			tree = getXmlContent(location) if isfile(location) else None
			servers = [x for x in tree.findall("server") if x.get("id") == str(serverId)] if tree is not None else []
			if servers:
				for server in servers:
					tree.remove(server)
				try:
					writeXmlContent(tree, location)
				except OSError as e:
					printl(f"{location}: {e}", self, "W")

	def deleteConfirm(self, result):
		if not result:
			return

		sel = self.getSelectedServer()
		self.forgetServer(sel.id.value)
		config.plugins.dreamplex.entriescount.value -= 1
		config.plugins.dreamplex.entriescount.save()
		config.plugins.dreamplex.Entries.remove(sel)
		config.plugins.dreamplex.Entries.save()
		config.plugins.dreamplex.save()
		configfile.save()
		self.updateList()


class DPS_ServerConfig(DPH_SettingsGroups, ConfigListScreen, Screen, DPH_PlexScreen):

	useMappings = False
	useHomeUsers = False
	authenticated = False

	# what waits for an answer. In the class: a closed screen has no attributes
	# of its own any more, and that answer finds this one
	request = None

	def __init__(self, session, entry, data=None):
		Screen.__init__(self, session)

		self.guiElements = getGuiElements()

		self["actions"] = ActionMap(["DPS_ServerConfig", "ColorActions"],
		{
			"green": self.keySave,
			"cancel": self.keyCancel,
			"exit": self.keyCancel,
			"yellow": self.keyYellow,
			"blue": self.keyBlue,
			"red": self.keyRed,
			"left": self.keyLeft,
			"right": self.keyRight,
			"ok": self.keyOk,
			"previousGroup": self.previousGroup,
			"nextGroup": self.nextGroup,
		}, -2)

		self["help"] = StaticText()

		self.settingsTitle = _("Server Config")
		self.setTitle(self.settingsTitle)

		self["btn_redText"] = Label()
		self["btn_red"] = Pixmap()

		self["btn_greenText"] = Label()
		self["btn_green"] = Pixmap()

		self["btn_yellowText"] = Label()
		self["btn_yellow"] = Pixmap()

		self["btn_blueText"] = Label()
		self["btn_blue"] = Pixmap()

		if entry is None:
			self.newmode = 1
			self.current = initServerEntryConfig()
			if data is not None:
				ipBlocks = data.get("server").split(".")
				self.current.name.value = data.get("serverName")
				self.current.ip.value = [int(ipBlocks[0]), int(ipBlocks[1]), int(ipBlocks[2]), int(ipBlocks[3])]
				self.current.port.value = int(data.get("port"))

		else:
			self.newmode = 0
			self.current = entry
			self.currentId = self.current.id.value
			printl(f"currentId: {self.currentId}", self, "D")

		self.cfglist = []
		ConfigListScreen.__init__(self, self.cfglist, session, on_change=self.settingChanged)

		self["config"].onSelectionChanged.append(self.updateHelp)

		self.onLayoutFinish.append(self.finishLayout)

		self.onShown.append(self.checkForPinUsage)

	def finishLayout(self):
		# first we set the pics for buttons
		self.setColorFunctionIcons()

		self.setKeyNames()

	def checkForPinUsage(self):
		self.onShown = []

		if not self.authenticated:
			if self.current.protectSettings.value:
				self.session.openWithCallback(self.askForPin, InputBox, title=_("Please enter the pincode!"), type=Input.PIN)
			else:
				self.authenticated = True
				self.createSetup()
		else:
			self.createSetup()

	def askForPin(self, enteredPin):
		if enteredPin is None:
			# EXIT. Without the pin the screen may not stay open: its list is
			# empty, but left and right would fill it and the buttons work
			self.close()
		else:
			try:
				isCorrect = int(enteredPin) == int(self.current.settingsPin.value)
			except ValueError:  # OK with nothing typed, or with letters
				isCorrect = False

			if isCorrect:
				self.authenticated = True
				self.createSetup()
			else:
				self.session.open(MessageBox, _("The pin was wrong! Returning ..."), MessageBox.TYPE_INFO)
				self.close()

	def createSetup(self):
		self.cfglist = []
		self.cfglist.append(getConfigListEntry(_("General Settings"), config.plugins.dreamplex.about, "-"))
		self.cfglist.append(getConfigListEntry(_(" > State"), self.current.state, _("Toggle state to on/off to show this server in the list or not.")))
		self.cfglist.append(getConfigListEntry(_(" > Autostart"), self.current.autostart, _("Enter this server automatically on startup.")))
		self.cfglist.append(getConfigListEntry(_(" > Name"), self.current.name, _("Simply a name for better overview")))
		self.cfglist.append(getConfigListEntry(_(" > Trailer"), self.current.loadExtraData, _("What the video button shows for a title: the trailers of the server (needs Plex Pass) or a search on YouTube (needs the package yt-dlp, System check installs it).")))

		self.cfglist.append(getConfigListEntry(_("Connection Settings"), config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_(" > Connection Type"), self.current.connectionType, _("Select your type how the box is reachable.")))

		self.cfglist.append(getConfigListEntry(_(" > Secure connection (https)"), self.current.secureConnection, _("Needed if secure connections are set to required in the settings of the server.")))

		if self.current.connectionType.value == "0" or self.current.connectionType.value == "1":  # IP or DNS
			self.cfglist.append(getConfigListEntry(_(" > Local Authentication"), self.current.localAuth, _("Use this if you secured your plex server in the settings.")))
			if self.current.connectionType.value == "0":
				self.addIpSettings()
			else:
				self.cfglist.append(getConfigListEntry(_(" >> DNS"), self.current.dns, _(" ")))
				self.cfglist.append(getConfigListEntry(_(" >> Port"), self.current.port, _(" ")))
			if getattr(self.current, "accessToken", None) is not None:
				self.cfglist.append(getConfigListEntry(_(" > Access Token (optional)"), self.current.accessToken, _("X-Plex-Token used to authenticate against this server. Overrides local authentication and plex.tv tokens.")))
			if self.current.localAuth.value:
				self.addMyPlexSettings()

		elif self.current.connectionType.value == "2":  # plex.tv
			self.addMyPlexSettings()

		self.cfglist.append(getConfigListEntry(_("Playback Settings"), config.plugins.dreamplex.about, _(" ")))

		self.cfglist.append(getConfigListEntry(_(" > Playback Type"), self.current.playbackType, _(" ")))
		self.useMappings = self.current.playbackType.value == "2"
		if self.current.playbackType.value == "0":
			self.cfglist.append(getConfigListEntry(_(" >> Convert DTS and TrueHD sound to AC3"), self.current.convertSound, _("For televisions and receivers without DTS. The server converts only the sound and leaves the picture as it is. With ServiceApp and exteplayer3 the receiver does it.")))

		elif self.current.playbackType.value == "1":
			self.cfglist.append(getConfigListEntry(_(" >> Use universal Transcoder"), self.current.universalTranscoder, _("You need gstreamer_fragmented installed for this feature! Please check in System ... ")))
			if not self.current.universalTranscoder.value:
				self.cfglist.append(getConfigListEntry(_(" >> Transcoding quality"), self.current.quality, _("You need gstreamer_fragmented installed for this feature! Please check in System ... ")))
				self.cfglist.append(getConfigListEntry(_(" >> Segmentsize in seconds"), self.current.segments, _("You need gstreamer_fragmented installed for this feature! Please check in System ... ")))
			else:
				self.cfglist.append(getConfigListEntry(_(" >> Transcoding video codec"), self.current.transcodeVideoCodec, _("H.264 works everywhere. HEVC/H.265 halves the bitrate but the server must be Plex Pass with hardware encoding enabled ('Enable HEVC video encoding' in Transcoder settings, not available on AMD) - if it cannot, the server silently falls back to H.264.")))
				# each codec has its own ladder, so only the one in use is shown
				if self.current.transcodeVideoCodec.value == "hevc":
					self.cfglist.append(getConfigListEntry(_(" >> Transcoding quality"), self.current.uniQualityHevc, _("Same bitrates as H.264 but a bigger picture at every step, because HEVC needs clearly less bitrate for the same quality. 1440p and 2160p ask a lot from the server and only pay off with a source of that resolution.")))
				else:
					self.cfglist.append(getConfigListEntry(_(" >> Transcoding quality"), self.current.uniQuality, _("You need gstreamer_fragmented installed for this feature! Please check in System ... ")))

		elif self.current.playbackType.value == "2":
			self.cfglist.append(getConfigListEntry(_("> Search and use forced subtitles"), self.current.useForcedSubtitles, _("Monitor playback to activate subtitles automatically if needed. You have to enable subtitles with the 'Text' button first.")))

			self.cfglist.append(getConfigListEntry(_("Subtitle Settings"), config.plugins.dreamplex.about, _(" ")))
			self.cfglist.append(getConfigListEntry(_(" >> Enable Subtitle renaming in direct local mode"), self.current.srtRenamingForDirectLocal, _("Renames filename.eng.srt automatically to filename.srt so e2 is able to read them.")))
			if self.current.srtRenamingForDirectLocal.value:
				self.cfglist.append(getConfigListEntry(_(" >> Target subtitle language"), self.current.subtitlesLanguage, _("Search string that should be removed from srt file.")))

		self.cfglist.append(getConfigListEntry(_("Wake On Lan Settings"), config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_(" > Use Wake on Lan (WoL)"), self.current.wol, _(" ")))

		if self.current.wol.value:
			self.cfglist.append(getConfigListEntry(_(" >> Mac address (Size: 12 alphanumeric no separator) only for WoL"), self.current.wol_mac, _(" ")))
			self.cfglist.append(getConfigListEntry(_(" >> Wait for server delay (max 180 seconds) only for WoL"), self.current.wol_delay, _(" ")))

		self.cfglist.append(getConfigListEntry(_("Sync Settings"), config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_(" > Sync Movies Media"), self.current.syncMovies, _("Sync this content.")))
		self.cfglist.append(getConfigListEntry(_(" > Sync Shows Media"), self.current.syncShows, _("Sync this content.")))
		self.cfglist.append(getConfigListEntry(_(" > Sync Music Media"), self.current.syncMusic, _("Sync this content.")))

		self.showSettings()

		self.useHomeUsers = self.current.myplexHomeUsers.value

		self.setKeyNames()

	def addIpSettings(self):
		self.cfglist.append(getConfigListEntry(_(" >> IP"), self.current.ip, _(" ")))
		self.cfglist.append(getConfigListEntry(_(" >> Port"), self.current.port, _(" ")))

	def addMyPlexSettings(self):
		self.cfglist.append(getConfigListEntry(_(" >> plex.tv URL"), self.current.myplexUrl, ''))
		self.cfglist.append(getConfigListEntry(_(" >> plex.tv Username"), self.current.myplexUsername, _("Leave username or password empty to sign in with a code: press blue, then enter the code at plex.tv/link.")))
		self.cfglist.append(getConfigListEntry(_(" >> plex.tv Password"), self.current.myplexPassword, ''))
		self.cfglist.append(getConfigListEntry(_(" >> plex.tv Token"), self.current.myplexToken, _("Filled in automatically after a successful login. You can also paste a token here to use one issued elsewhere - leave it empty to force a fresh login with the username and password above.")))

		self.cfglist.append(getConfigListEntry(_(" >> plex.tv Home Users"), self.current.myplexHomeUsers, _("Use Home Users?")))
		if self.current.myplexHomeUsers.value:
			self.cfglist.append(getConfigListEntry(_(" >> Ask for the user at the start"), self.current.askForUser, _("Shows the list of users when this server is opened. Without a choice it is not opened.")))
			self.cfglist.append(getConfigListEntry(_(" >> Use Settings Protection"), self.current.protectSettings, _("Ask for pin?")))
			if self.current.protectSettings.value:
				self.cfglist.append(getConfigListEntry(_(" >> Settings Pincode"), self.current.settingsPin, _("Pincode for changing settings")))

			self.cfglist.append(getConfigListEntry(_(" >> plex.tv Pin Protection"), self.current.myplexPinProtect, _("Use Pinprotection for switch back to plex.tv user?")))
			if self.current.myplexPinProtect.value:
				self.cfglist.append(getConfigListEntry(_(" >> plex.tv Pincode"), self.current.myplexPin, _("Pincode for switching back from any home user.")))

	def updateHelp(self):
		cur = self["config"].getCurrent()
		printl(f"cur: {cur}", self, "D")
		self["help"].setText(cur[2] if cur else "")

	def usesPlexTv(self):
		return self.current.localAuth.value or self.current.connectionType.value == "2"

	def setKeyNames(self):
		self["btn_greenText"].setText(_("Save"))

		if self.useMappings and self.newmode == 0:
			self["btn_yellowText"].setText(_("Mappings"))
			self["btn_yellowText"].show()
			self["btn_yellow"].show()
		elif self.current.localAuth.value:
			self["btn_yellowText"].setText(_("get local auth Token"))
			self["btn_yellowText"].show()
			self["btn_yellow"].show()
		else:
			self["btn_yellowText"].hide()
			self["btn_yellow"].hide()

		if self.usesPlexTv():
			if self.useHomeUsers and self.newmode == 0:
				self["btn_redText"].setText(_("Home Users"))
				self["btn_redText"].show()
				self["btn_red"].show()
			else:
				self["btn_redText"].hide()
				self["btn_red"].hide()

			self["btn_blueText"].setText(_("Sign in to plex.tv"))

			self["btn_blueText"].show()
			self["btn_blue"].show()
		else:
			self["btn_redText"].hide()
			self["btn_red"].hide()
			self["btn_blueText"].hide()
			self["btn_blue"].hide()

	def settingChanged(self):
		"""Rebuild the list: which rows it has depends on some of its values.

		keyLeft() and keyRight() do it themselves. OK does not come through
		them: the image flips a yes/no, or opens a menu with the choices, and
		says so only here. Yes/no and choices only: a text or a number changes
		at every key, and no row depends on one.
		"""

		current = self["config"].getCurrent()  # None while the pin is not given
		if current and isinstance(current[1], (ConfigBoolean, ConfigSelection)):
			self.createSetup()

	def keyLeft(self):
		if self.group is not None:
			ConfigListScreen.keyLeft(self)
			self.createSetup()

	def keyRight(self):
		if self.group is not None:
			ConfigListScreen.keyRight(self)
			self.createSetup()

	def ask(self, work, onAnswer):
		"""
		Ask plex.tv or the server off the main loop, as both can be out of reach.
		The colour keys do nothing until the answer comes, and EXIT is the end
		of it.
		"""

		self.request = request = object()

		def onDone(result, error):
			if request is not self.request:
				printl("screen closed meanwhile, leaving ...", self, "D")
				return

			self.request = None
			onAnswer(result, error)

		self["help"].setText(_("Loading..."))
		runInThread(work, onDone, screen=self)

	def keySave(self):
		if self.request is not None:
			printl("still asking, leaving ...", self, "D")
			return

		plexInstance = Singleton().getPlexInstance(PlexLibrary(self.session, self.current))

		usesPlexTv = self.current.connectionType.value == "2"

		def work():
			if usesPlexTv:
				return plexInstance.getSharedServerForPlexUser()

			url = f"{plexInstance.http}://{plexInstance.g_host}:{plexInstance.serverConfig_port}"
			return plexInstance.getXmlTreeFromUrl(url)

		self.ask(work, lambda xmlResponse, error: self.onServerAsked(plexInstance, xmlResponse, error))

	def onServerAsked(self, plexInstance, xmlResponse, error):
		answered = error is None and xmlResponse is not False
		machineIdentifiers = ""

		if answered:
			machineIdentifier = xmlResponse.get("machineIdentifier")
			if machineIdentifier is not None:
				machineIdentifiers += machineIdentifier

			# plex.tv lists the servers of the account
			for server in xmlResponse.findall("Server"):
				machineIdentifier = server.get("machineIdentifier")
				if machineIdentifier is not None:
					machineIdentifiers += f", {machineIdentifier}"

		# remote playback finds the server by this. No answer is no reason to
		# forget the one we have
		if machineIdentifiers:
			self.current.machineIdentifier.value = machineIdentifiers
		printl(f"machineIdentifier: {self.current.machineIdentifier.value}", self, "D")

		# Only sign in to plex.tv when there is no token yet. Re-authenticating
		# on every save breaks servers provisioned with a token but no stored
		# password (the token is what runtime uses anyway - see
		# signIn), turning any edit into "Invalid email, username, or
		# password". Clear the token field to force a fresh login.
		needsToken = self.usesPlexTv() and not self.current.myplexToken.value

		# without a token the library has already tried to sign in, see
		# signIn(). If nobody answered, trying once more is only a longer wait
		signInUnanswered = plexInstance.g_error and plexInstance.getLastResponse() is None

		if needsToken and not signInUnanswered:
			if self.current.myplexUsername.value and self.current.myplexPassword.value:
				self.keyBlue()
			else:
				self.session.openWithCallback(self.onSignedInAndSave, DPS_SignIn)
		elif signInUnanswered or not answered:
			message = (_("Error:") + "\n%s") % (plexInstance.lastError or error)
			self.session.openWithCallback(self.saveNow, MessageBox, message, MessageBox.TYPE_INFO)
		else:
			self.saveNow()

	def saveNow(self, retval=None):
		if self.newmode == 1:
			config.plugins.dreamplex.entriescount.value += 1

		config.plugins.dreamplex.entriescount.save()
		config.plugins.dreamplex.Entries.save()
		config.plugins.dreamplex.save()
		configfile.save()

		self.close()

	def keyOk(self):
		if not self.openGroup():
			self.keyOK()  # what the image does with it: on/off, the choices or the keyboard

	def keyCancel(self):
		if self.closeGroup():
			return

		if self.newmode == 1:
			config.plugins.dreamplex.Entries.remove(self.current)
		else:
			# all of it: the image only takes back the rows that are shown, and
			# which ones these are depends on what was changed
			for item in self.current.dict().values():
				item.cancel()
		ConfigListScreen.cancelConfirm(self, True)

	def keyYellow(self):
		if self.request is not None:
			printl("still asking, leaving ...", self, "D")
			return

		# as in setKeyNames(): a new server has no id yet
		if self.useMappings and self.newmode == 0:
			self.plexInstance = Singleton().getPlexInstance(PlexLibrary(self.session, self.current))
			self.ask(self.plexInstance.getServerSectionPaths, self.onSectionPathsAsked)

		elif self.current.localAuth.value:
			# now that we know the server we establish global plexInstance
			self.plexInstance = plexInstance = Singleton().getPlexInstance(PlexLibrary(self.session, self.current))

			ipInConfig = "%d.%d.%d.%d" % tuple(self.current.ip.value)
			self.ask(lambda: plexInstance.getPlexUserTokenForLocalServerAuthentication(ipInConfig), self.onLocalTokenAsked)

	def onSectionPathsAsked(self, serverpaths, error):
		self.updateHelp()
		self.session.open(DPS_Mappings, self.currentId, serverpaths or [])

	def onLocalTokenAsked(self, token, error):
		self.updateHelp()

		if token:
			self.current.myplexLocalToken.value = token
			self.current.myplexLocalToken.save()
			self.session.open(MessageBox, (_("Local Token:") + "\n%s \n" + _("for the user:") + "\n%s") % (token, self.current.myplexTokenUsername.value), MessageBox.TYPE_INFO)
		else:
			self.session.open(MessageBox, self.getSignInError(error), MessageBox.TYPE_INFO)

	def getSignInError(self, error):
		# what plex.tv said, or why it did not say anything
		response = self.plexInstance.getLastResponse() or self.plexInstance.lastError or error

		return (_("Error:") + "\n%s \n" + _("for the user:") + "\n%s") % (response, self.current.myplexTokenUsername.value)

	def keyBlue(self):
		if self.request is not None:
			printl("still asking, leaving ...", self, "D")
			return

		if self.current.myplexUsername.value and self.current.myplexPassword.value:
			# now that we know the server we establish global plexInstance
			self.plexInstance = Singleton().getPlexInstance(PlexLibrary(self.session, self.current))
			self.ask(self.plexInstance.getNewMyPlexToken, self.onTokenAsked)
		else:
			self.session.openWithCallback(self.onSignedIn, DPS_SignIn)

	def onSignedInAndSave(self, account=None):
		if self.storeAccount(account):
			self.keySave()  # once more, plex.tv names its servers now
		else:
			self.saveNow()  # the rest of the settings shall not be lost

	def onSignedIn(self, account=None):
		"""back from the screen with the code, without an account after EXIT"""
		if self.storeAccount(account):
			self.createSetup()
			self.session.open(MessageBox, _("Signed in to plex.tv as %s.") % account["username"], MessageBox.TYPE_INFO, timeout=5)

	def storeAccount(self, account):
		if account:
			for item, value in (
				(self.current.myplexToken, account["token"]),
				(self.current.myplexTokenUsername, account["username"]),
				(self.current.myplexUsername, account["username"]),
				(self.current.myplexId, account["id"])
			):
				item.value = value
				item.save()
		return account is not None

	def onTokenAsked(self, token, error):
		if token:
			self.session.openWithCallback(self.saveNow, MessageBox, (_("plex.tv Token:") + "\n%s \n" + _("for the user:") + "\n%s \n" + _("with the id:") + "\n%s") % (token, self.current.myplexTokenUsername.value, self.current.myplexId.value), MessageBox.TYPE_INFO)
		else:
			self.session.openWithCallback(self.saveNow, MessageBox, self.getSignInError(error), MessageBox.TYPE_INFO)

	def keyRed(self):
		if self.request is not None:
			printl("still asking, leaving ...", self, "D")
			return

		if self.useHomeUsers and self.newmode == 0 and self.usesPlexTv():
			serverID = self.currentId
			plexInstance = Singleton().getPlexInstance(PlexLibrary(self.session, self.current))
			self.session.open(DPS_Users, serverID, plexInstance)
