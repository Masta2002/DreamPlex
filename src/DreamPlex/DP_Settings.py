# -*- coding: utf-8 -*-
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
#=================================
#IMPORT
#=================================
from enigma import eListboxPythonMultiContent, gFont, RT_HALIGN_LEFT, RT_VALIGN_CENTER

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components.config import config, getConfigListEntry, configfile
from Components.Label import Label
from Components.Pixmap import Pixmap

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen

from .__common__ import printl2 as printl, isServiceAppInstalled
from . import _  # _ is translation

from .DP_PathSelector import DPS_PathSelector
from .DP_Display import displayLayout
from .DP_ThreeD import threeD
from .DPH_ScreenHelper import DPH_PlexScreen
from .DP_ViewFactory import getGuiElements

#===============================================================================
#
#===============================================================================


class DPS_Settings(Screen, ConfigListScreen, HelpableScreen, DPH_PlexScreen):

	_hasChanged = False
	_session = None
	skins = None

	def __init__(self, session):
		printl("", self, "S")

		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		DPH_PlexScreen.__init__(self)

		self.guiElements = getGuiElements()

		self.cfglist = []
		ConfigListScreen.__init__(self, self.cfglist, session, on_change=self._changed)

		self._hasChanged = False

		self["Title"] = Label(_("System Settings"))
		self["btn_greenText"] = Label()
		self["btn_green"] = Pixmap()

		self["help"] = StaticText()

		self["setupActions"] = ActionMap(["SetupActions", "ColorActions", "DPS_Settings"],
		{
			"green": self.keySave,
			"red": self.keyCancel,
			"cancel": self.keyCancel,
			"ok": self.ok,
			"left": self.keyLeft,
			"right": self.keyRight,
			"bouquet_up": self.keyBouquetUp,
			"bouquet_down": self.keyBouquetDown,
		}, -2)

		self.createSetup()

		self["config"].onSelectionChanged.append(self.updateHelp)
		self.onLayoutFinish.append(self.finishLayout)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def finishLayout(self):
		printl("", self, "S")

		# first we set the pics for buttons
		self.setColorFunctionIcons()

		self["btn_greenText"].hide()
		self["btn_green"].hide()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def createSetup(self):
		printl("", self, "S")

		separator = "".ljust(240, "_")

		self.cfglist = []

		# GENERAL SETTINGS
		self.cfglist.append(getConfigListEntry(_("General Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_("> Boxname"), config.plugins.dreamplex.boxName, _("Enter the name of your box, e.g. Livingroom.")))
		self.cfglist.append(getConfigListEntry(_("> Used Skin"), config.plugins.dreamplex.skin, _("The new skin is used when the plugin is opened the next time.")))
		self.cfglist.append(getConfigListEntry(_("> Show Plugin in Main Menu"), config.plugins.dreamplex.showInMainMenu, _("Use this to start the plugin direct in the main menu.")))
		self.cfglist.append(getConfigListEntry(_("> Use Cache for Sections"), config.plugins.dreamplex.useCache, _("Save plex server answers in cache to speed up a bit.")))
		self.cfglist.append(getConfigListEntry(_("> Use Picture Cache"), config.plugins.dreamplex.usePicCache, _("Use this only if you do have enough space on your hdd drive or flash.")))
		self.cfglist.append(getConfigListEntry(_("> Show Player Poster on external LCD"), config.plugins.dreamplex.lcd4linux, _("e.g. lcd4linux")))

		# USERINTERFACE SETTINGS
		self.cfglist.append(getConfigListEntry(_("Userinterface Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_("> Menus as a list on the left"), config.plugins.dreamplex.menuLeft, _("Main menu and server menu, instead of the way the skin shows them.")))
		if min(displayLayout.getSize()) > 0:
			self.cfglist.append(getConfigListEntry(_("> DreamPlex on the display of the receiver"), config.plugins.dreamplex.displaySkin, _("Shows the selected title and what is playing, on large displays with the poster. Off leaves it to the skin of the display.")))
		self.cfglist.append(getConfigListEntry(_("> Summerize Servers"), config.plugins.dreamplex.summerizeServers, _("Summerize servers in an additional menu step. (plex.tv only)")))
		self.cfglist.append(getConfigListEntry(_("> Summerize Sections"), config.plugins.dreamplex.summerizeSections, _("Summerize sections in an additional menu step.")))
		self.cfglist.append(getConfigListEntry(_("> Show Filter for Section"), config.plugins.dreamplex.showFilter, _("Show additional filter in an additional menu step e.g. OnDeck")))
		self.cfglist.append(getConfigListEntry(_("> Show Seen/Unseen count in TvShows"), config.plugins.dreamplex.showUnSeenCounts, _("Calculate and show them for tv shows.")))
		self.cfglist.append(getConfigListEntry(_("> Start with Filtermode"), config.plugins.dreamplex.startWithFilterMode, _("Start with filtermode in any media view.")))
		self.cfglist.append(getConfigListEntry(_("> Exit function in Player"), config.plugins.dreamplex.exitFunction, _("Specifiy what the exit button in the player should do.")))

		self.cfglist.append(getConfigListEntry(_("> Show Backdrops as Videos"), config.plugins.dreamplex.useBackdropVideos, _("Use this if you have m1v videos as backdrops")))
		self.cfglist.append(getConfigListEntry(_("> Stop Live TV on startup"), config.plugins.dreamplex.stopLiveTvOnStartup, _("Stop live TV. Enables 'play themes', 'use backdrop videos'")))

		# playing themes stops live tv for this reason we enable this only if live stops on startup is set
		# also backdrops as video needs to turn of live tv
		if config.plugins.dreamplex.stopLiveTvOnStartup.value:
			# if backdrop videos are active we have to turn off theme playback
			if config.plugins.dreamplex.useBackdropVideos.value:
				config.plugins.dreamplex.playTheme.value = False
			else:
				self.cfglist.append(getConfigListEntry(_(">> Play Themes in TV Shows"), config.plugins.dreamplex.playTheme, _("Plays tv show themes automatically.")))
		else:
			# if the live startup stops is not set we have to turn of playtheme automatically
			config.plugins.dreamplex.playTheme.value = False
			#config.plugins.dreamplex.useBackdropVideos.value = False

		if config.plugins.dreamplex.useBackdropVideos.value:
			config.plugins.dreamplex.fastScroll.value = False
			config.plugins.dreamplex.liveTvInViews.value = False
		else:
			self.cfglist.append(getConfigListEntry(_("> Use fastScroll as default"), config.plugins.dreamplex.fastScroll, _("No update for addiontal informations in media views to speed up.")))
			if not config.plugins.dreamplex.stopLiveTvOnStartup.value:
				self.cfglist.append(getConfigListEntry(_("> Show liveTv in Views instead of backdrops"), config.plugins.dreamplex.liveTvInViews, _("Show live tv while you are navigating through your libs.")))

		self.cfglist.append(getConfigListEntry(_("> Show additional data for plex.tv sections"), config.plugins.dreamplex.showDetailsInList, _("If server summerize is off you can here add additional information for better overview.")))
		if config.plugins.dreamplex.showDetailsInList.value:
			self.cfglist.append(getConfigListEntry(_("> Detail type for additional data"), config.plugins.dreamplex.showDetailsInListDetailType, _("Specifiy the type of additional data.")))

		# VIEW SETTINGS
		self.cfglist.append(getConfigListEntry(_("View Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_("> Remember the last use of a library"), config.plugins.dreamplex.rememberLibrary, _("Opens a library with the view, the filter and the title that were used last.")))
		self.cfglist.append(getConfigListEntry(_("> Default View for Movies"), config.plugins.dreamplex.defaultMovieView, _("Specify what view type should start automatically.")))
		self.cfglist.append(getConfigListEntry(_("> Default View for Shows"), config.plugins.dreamplex.defaultShowView, _("Specify what view type should start automatically.")))
		self.cfglist.append(getConfigListEntry(_("> Default View for Music"), config.plugins.dreamplex.defaultMusicView, _("Specify what view type should start automatically.")))

		self.cfglist.append(getConfigListEntry(_("> Default View for mixed content"), config.plugins.dreamplex.defaultMixedView, _("Specify what view type should start automatically.")))

		self.cfglist.append(getConfigListEntry(_("> Load pictures of new titles in the background"), config.plugins.dreamplex.newTitles, _("When a server is opened: the 50 newest films and shows of each library, at most once an hour.")))
		self.cfglist.append(getConfigListEntry(_("> Size of the covers in the poster wall"), config.plugins.dreamplex.coverSize, _("Small shows 39 titles, normal 18, large 12.")))

		# PLAYER SETTINGS
		self.cfglist.append(getConfigListEntry(_("Player Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))
		if isServiceAppInstalled():
			self.cfglist.append(getConfigListEntry(_("> Player for streams"), config.plugins.dreamplex.playerService, _("Plays streams with the chosen player.")))
		self.cfglist.append(getConfigListEntry(_("> Skip the intro"), config.plugins.dreamplex.skipIntro, _("Only if the server has found it, that needs a Plex Pass.")))
		self.cfglist.append(getConfigListEntry(_("> Skip the credits"), config.plugins.dreamplex.skipCredits, _("Only if the server has found it, that needs a Plex Pass.")))
		self.cfglist.append(getConfigListEntry(_("> Countdown to the next title"), config.plugins.dreamplex.nextTitleCountdown, _("Announces the next title at the credits or at the end. Only if the titles are played one after the other.")))
		self.cfglist.append(getConfigListEntry(_("> Always show the whole picture"), config.plugins.dreamplex.wholePicture, _("Black bars instead of a stretched or cut picture while the player is open, whatever is set for TV.")))
		if threeD.getModes():
			self.cfglist.append(getConfigListEntry(_("> Menus in 3D with 3D films"), config.plugins.dreamplex.threeD, _("Recognized by the name of the file, e.g. 3D.HSBS. The TV has to be switched to 3D itself.")))
		self.cfglist.append(getConfigListEntry(_("> Audio track in the language of the receiver"), config.plugins.dreamplex.autoLanguage, _("Switches to the first audio track in this language when a title starts.")))

		# PATH SETTINGS
		self.cfglist.append(getConfigListEntry(_("Path Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))

		self.mediafolderpath = getConfigListEntry(_("> Media Folder Path"), config.plugins.dreamplex.mediafolderpath, _("/hdd/dreamplex/medias"))
		self.cfglist.append(self.mediafolderpath)

		self.configfolderpath = getConfigListEntry(_("> Config Folder Path"), config.plugins.dreamplex.configfolderpath, _("/hdd/dreamplex/config"))
		self.cfglist.append(self.configfolderpath)

		self.cachefolderpath = getConfigListEntry(_("> Cache Folder Path"), config.plugins.dreamplex.cachefolderpath, _("/hdd/dreamplex/cache"))
		self.cfglist.append(self.cachefolderpath)

		self.playerTempPath = getConfigListEntry(_("> Player Temp Path"), config.plugins.dreamplex.playerTempPath, _("/tmp"))
		self.cfglist.append(self.playerTempPath)

		self.logfolderpath = getConfigListEntry(_("> Log Folder Path"), config.plugins.dreamplex.logfolderpath, _("/tmp"))
		self.cfglist.append(self.logfolderpath)

		# REMOTE
		self.cfglist.append(getConfigListEntry(_("Remote Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_("> Activate Remote Player"), config.plugins.dreamplex.remoteAgent, _("Activate to be able to use with any app with remote function for Plex.")))
		if config.plugins.dreamplex.remoteAgent.value:
			self.cfglist.append(getConfigListEntry(_("> Remote Player Port"), config.plugins.dreamplex.remotePort, _("Change the port to your needs.")))

		# MISC
		self.cfglist.append(getConfigListEntry(_("Misc Settings") + " " + separator, config.plugins.dreamplex.about, _(" ")))
		self.cfglist.append(getConfigListEntry(_("> Debug Mode"), config.plugins.dreamplex.debugMode, _("Enable only if needed. Slows down rapidly.")))

		if config.plugins.dreamplex.debugMode.value:
			self.cfglist.append(getConfigListEntry(_("> Write debugfile"), config.plugins.dreamplex.writeDebugFile, _("Without this option we just print to console.")))

		self["config"].list = self.cfglist
		self["config"].l.setList(self.cfglist)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def _changed(self):
		printl("", self, "S")

		self._hasChanged = True

		self["btn_greenText"].show()
		self["btn_greenText"].setText(_("Save"))
		self["btn_green"].show()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def updateHelp(self):
		printl("", self, "S")

		cur = self["config"].getCurrent()
		printl(f"cur: {cur}", self, "D")
		self["help"].text = cur and cur[2] or "empty"

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def ok(self):
		printl("", self, "S")

		cur = self["config"].getCurrent()

		if cur == self.mediafolderpath:
			self.session.openWithCallback(self.savePathConfig, DPS_PathSelector, self.mediafolderpath[1].value, "media")

		elif cur == self.configfolderpath:
			self.session.openWithCallback(self.savePathConfig, DPS_PathSelector, self.configfolderpath[1].value, "config")

		elif cur == self.playerTempPath:
			self.session.openWithCallback(self.savePathConfig, DPS_PathSelector, self.playerTempPath[1].value, "player")

		elif cur == self.logfolderpath:
			self.session.openWithCallback(self.savePathConfig, DPS_PathSelector, self.logfolderpath[1].value, "log")

		elif cur == self.cachefolderpath:
			self.session.openWithCallback(self.savePathConfig, DPS_PathSelector, self.cachefolderpath[1].value, "cache")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def savePathConfig(self, pathValue, myType):
		printl("", self, "S")

		printl(f"pathValue: {pathValue}", self, "D")
		printl(f"type: {myType}", self, "D")

		if pathValue is not None:

			if myType == "media":
				self.mediafolderpath[1].value = pathValue

			elif myType == "config":
				self.configfolderpath[1].value = pathValue

			elif myType == "player":
				self.playerTempPath[1].value = pathValue

			elif myType == "log":
				self.logfolderpath[1].value = pathValue

			elif myType == "cache":
				self.cachefolderpath[1].value = pathValue

		config.plugins.dreamplex.save()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def keySave(self):
		printl("", self, "S")

		config.plugins.dreamplex.entriescount.save()
		config.plugins.dreamplex.Entries.save()
		config.plugins.dreamplex.save()
		configfile.save()
		self.close(None)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def keyLeft(self):
		printl("", self, "S")

		ConfigListScreen.keyLeft(self)
		self.createSetup()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def keyRight(self):
		printl("", self, "S")

		ConfigListScreen.keyRight(self)
		self.createSetup()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def keyBouquetUp(self):
		printl("", self, "S")

		self["config"].instance.moveSelection(self["config"].instance.pageUp)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def keyBouquetDown(self):
		printl("", self, "S")

		self["config"].instance.moveSelection(self["config"].instance.pageDown)

		printl("", self, "C")


#===============================================================================
#
#===============================================================================
class DPS_ServerEntryList(MenuList):

	def __init__(self, menuList, enableWrapAround=True):
		printl("", self, "S")

		MenuList.__init__(self, menuList, enableWrapAround, eListboxPythonMultiContent)
		self.l.setFont(0, gFont("Regular", 20))
		self.l.setFont(1, gFont("Regular", 18))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def postWidgetCreate(self, instance):
		printl("", self, "S")

		MenuList.postWidgetCreate(self, instance)
		instance.setItemHeight(20)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def buildList(self):
		printl("", self, "S")

		self.list = []

		for entry in config.plugins.dreamplex.Entries:
			res = [entry]
			res.append((eListboxPythonMultiContent.TYPE_TEXT, 55, 0, 200, 20, 1, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(entry.name.value)))

			if entry.connectionType.value == "2":
				text1 = entry.myplexUrl.value
				text2 = entry.myplexUsername.value
			else:
				text1 = "%d.%d.%d.%d" % tuple(entry.ip.value)
				text2 = "%d" % entry.port.value

			res.append((eListboxPythonMultiContent.TYPE_TEXT, 260, 0, 150, 20, 1, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(text1)))
			res.append((eListboxPythonMultiContent.TYPE_TEXT, 450, 0, 80, 20, 1, RT_HALIGN_LEFT | RT_VALIGN_CENTER, str(text2)))
			self.list.append(res)

		self.l.setList(self.list)
		self.moveToIndex(0)

		printl("", self, "C")
