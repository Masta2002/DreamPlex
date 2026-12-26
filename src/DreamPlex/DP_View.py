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
#===============================================================================
# IMPORT
#===============================================================================
import os

from os import walk
from os.path import join
from random import shuffle

#noinspection PyUnresolvedReferences
from enigma import eTimer

from Components.ActionMap import HelpableActionMap
from Components.Label import Label
from Components.config import config
from Components.Pixmap import Pixmap, MultiPixmap
from Components.ProgressBar import ProgressBar
from Components.ScrollLabel import ScrollLabel
from Components.AVSwitch import AVSwitch
from Components.Sources.List import List

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox

from Tools.Directories import fileExists

from enigma import eServiceReference
from enigma import ePicLoad


from urllib.parse import quote_plus


from .DP_Settings import DPS_Settings
from .DP_Server import DPS_Server

from .DPH_StillPicture import StillPicture
from .DPH_Singleton import Singleton
from .DPH_ScreenHelper import DPH_ScreenHelper, DPH_MultiColorFunctions, DPH_Screen, DPH_Filter
from .DP_ViewFactory import getNoneDirectoryElements, getDefaultDirectoryElementsList, getGuiElements

from .DP_Display import ShowsOnDisplay
from .DP_Memory import libraryMemory
from .DP_ThreeD import threeD
from .__common__ import printl2 as printl, loadPicture, durationToTime, getLiveTv, encodeThat, getXmlContent, getSkinResolution, runInThread, fireAndForget, getRatingValue, downloadToFile
from .__plugin__ import Plugin
from . import _  # _ is translation
from .DP_Config import defaultSkinsFolderPath

#===========================================================================
#
#===========================================================================


class DP_View(ShowsOnDisplay, DPH_Screen, DPH_ScreenHelper, DPH_MultiColorFunctions, DPH_Filter):

	ON_CLOSED_CAUSE_CHANGE_VIEW = 1
	ON_CLOSED_CAUSE_SAVE_DEFAULT = 2
	ON_CLOSED_CAUSE_CHANGE_VIEW_FORCE_UPDATE = 3

	onNumberKeyLastChar = "#"
	returnTo = None
	currentEntryDataDict = {}
	currentIndexDict = {}
	currentTagTypeDict = {}
	showMedia = False
	showDetail = False
	isFolder = False
	forceUpdate = False
	lastTagType = None
	sessionData = False

	# position in the "pixmaps" of the skin; new ones only at the end
	CODEC_PIXMAPS = {"VC1": 0, "H264": 1, "MPEG4": 2, "MPEG2VIDEO": 3, "HEVC": 4, "H265": 4, "AV1": 5, "VP9": 6}
	SOUND_PIXMAPS = {"DCA": 0, "AC3": 1, "MP2": 2, "MP3": 3, "EAC3": 4, "AAC": 5, "OPUS": 6, "TRUEHD": 7, "DCA-MA": 8, "FLAC": 9, "PCM": 10}
	CHANNELS_PIXMAPS = {"2": 0, "3": 1, "6": 2, "7": 3, "8": 4, "9": 5}
	RESOLUTION_PIXMAPS = {"1080": 0, "720": 1, "480": 2, "576": 2, "SD": 2, "2160": 3, "4K": 3}
	ASPECT_PIXMAPS = ((1.5, 0), (2.1, 1), (2.28, 3), (99, 2))  # up to this ratio: 4:3, 16:9, 2.20, 2.35
	RATED_PIXMAPS = {
		"PG-13": 0, "TV-14": 0, "PG": 1, "TV-PG": 1, "R": 2, "14A": 2, "NC-17": 3, "TV-MA": 3, "G": 4, "TV-G": 4, "TV-Y": 4, "0": 4,
		"NOT RATED": 5, "NR": 5, "UNRATED": 5, "6": 6, "TV-Y7": 6, "12": 7, "16": 8, "18": 9
	}

	backdrop_postfix = ""
	poster_postfix = ""
	image_prefix = ""
	whatPoster = None
	whatBackdrop = None
	myParams = None
	seenUrl = None
	unseenUrl = None
	deleteUrl = None
	refreshUrl = None
	details = None
	extraData = None
	context = None
	resetPoster = True
	resetBackdrop = True
	posterHeight = None
	posterWidth = None
	backdropHeight = None
	backdropWidth = None
	EXpicloadPoster = None
	EXpicloadBackdrop = None
	EXscale = None
	playTheme = False
	startPlaybackNow = False
	changePoster = True
	changeBackdrop = True
	fastScroll = False
	viewStep = 0  # we use this to know the steps we did to store the changes form subviews
	viewChangeStorage = {}  # we use this to save changed value if we have subViews
	loadedStillPictureLib = False  # until we do not know if we can load the libs it will be false
	usedStillPicture = False
	refreshTimer = None  # initial value to stay agile in list of media
	selection = None  # this stores the current list entry of list
	leaving = False  # we use this to know if we are going deeper into the lib or leaving e.g. show - season - episode

	playerData = {}  # inital playerData dict
	currentQueuePosition = 0  # this is the current selection id
	detailsPaneVisible = False  # is shortDescription or details visible
	autoPlayMode = False
	resumeMode = True
	currentFunctionLevel = "1"
	currentService = None
	miniTvInUse = False
	keyOneDisabled = False
	filterMode = False
	playbackMode = "default"
	themeMusicIsRunning = False
	lastPlayedTheme = None
	filterableContent = False
	subtitlesList = None
	subtitleData = None

	#===========================================================================
	#
	#===========================================================================
	def __init__(self, viewClass, libraryName, loadLibraryFnc, viewParams):
		"""
		@param viewClass: is the screen session (eg DP_ViewShows)
		@param libraryName: movie, show, music
		@type loadLibraryFnc: is loadLibrary Function from Lib_class (eg DP_LibShows)
		@param viewParams: are the params for dynamic screen handling from skin params
		@return:
		"""
		printl("", self, "S")
		DPH_Screen.__init__(self, viewClass)
		self.initDisplay()
		self.viewParams = viewParams
		self.miniTv = self.viewParams["settings"]["miniTv"]

		if self.miniTv:
			DPH_ScreenHelper.__init__(self, forceMiniTv=True)
		else:
			DPH_ScreenHelper.__init__(self)

		DPH_MultiColorFunctions.__init__(self)
		DPH_Filter.__init__(self)

		self.initScreen(libraryName)

		printl(f"viewParams: {self.viewParams}", self, "D")
		printl(f"libraryName: {libraryName}", self, "D")

		self.skinName = self.viewParams["settings"]["screen"]
		printl(f"self.skinName: {self.skinName}", self, "D")

		self.currentViewName = str(self.viewParams["settings"]["name"])
		printl(f"self.currentViewName: {self.currentViewName}", self, "D")

		self.currentViewType = str(self.viewParams["settings"]["type"])

		self.stillPictureEnabledInView = self.viewParams["settings"]["backdropVideos"]
		self.stillPictureEnabledInSettings = config.plugins.dreamplex.useBackdropVideos.value

		self.plexInstance = Singleton().getPlexInstance()

		self.libraryName = libraryName
		self.loadLibrary = loadLibraryFnc

		self.setListViewElementsCount()

		self.skinResulution = getSkinResolution()

		self.usePicCache = config.plugins.dreamplex.usePicCache.value

		self.noneDirectoryElementsList = getNoneDirectoryElements()
		self.directoryElementsList = getDefaultDirectoryElementsList()

		# Initialise library list
		myList = []
		self["listview"] = List(myList, True)

		self.seenPng = None
		self.unseenPng = None
		self.startedPng = None

		self["actions"] = HelpableActionMap(self, "DP_View",
		{
			"ok": (self.onKeyOk, ""),
			"cancel": (self.onKeyCancel, ""),
			"left": (self.onKeyLeft, ""),
			"right": (self.onKeyRight, ""),
			"up": (self.onKeyUp, ""),
			"down": (self.onKeyDown, ""),
			"info": (self.onKeyInfo, ""),
			"menu": (self.onKeyMenu, ""),
			"video": (self.onKeyVideo, ""),
			"audio": (self.onKeyAudio, ""),
			"red": (self.onKeyRed, ""),
			"yellow": (self.onKeyYellow, ""),
			"blue": (self.onKeyBlue, ""),
			"green": (self.onKeyGreen, ""),
			"text": (self.onKeyText, ""),
			"red_long": (self.onKeyRedLong, ""),
			"yellow_long": (self.onKeyYellowLong, ""),
			"blue_long": (self.onKeyBlueLong, ""),

			"bouquet_up": (self.bouquetUp, ""),
			"bouquet_down": (self.bouquetDown, ""),

		}, -2)

		self.guiElements = getGuiElements()

		# set navigation values
		#DP_View.setListViewElementsCount("DPS_ViewList")

		# get needed config parameters
		self.mediaPath = config.plugins.dreamplex.mediafolderpath.value
		self.fastScroll = config.plugins.dreamplex.fastScroll.value
		self.liveTvInViews = config.plugins.dreamplex.liveTvInViews.value
		self.startWithFilterMode = config.plugins.dreamplex.startWithFilterMode.value

		# get data from plex library
		self.image_prefix = self.plexInstance.getServerName().lower()

		# get server config
		self.serverConfig = self.plexInstance.getServerConfig()

		# init skin elements
		self.setMultiLevelElements(levels=4)

		self["totalLabel"] = Label()
		self["totalLabel"].setText(_("Total:"))
		self["total"] = Label()

		self["number_key_popup"] = Label()
		self["number_key_popup"].hide()

		self["paginationLabel"] = Label()
		self["paginationLabel"].setText(_("Pages:"))
		self["pagination"] = Label()

		self["btn_red"] = Pixmap()
		self["btn_yellow"] = Pixmap()
		self["btn_blue"] = Pixmap()
		self["btn_green"] = Pixmap()

		self["btn_redText"] = Label()
		self["btn_yellowText"] = Label()
		self["btn_blueText"] = Label()
		self["btn_greenText"] = Label()
		self["threeD"] = Label("3D")

		self["sound"] = MultiPixmap()

		self["soundchannels"] = MultiPixmap()

		self["resolution"] = MultiPixmap()

		self["aspect"] = MultiPixmap()

		self["codec"] = MultiPixmap()

		self["rated"] = MultiPixmap()

		# rotating busy spinner + caption, shown while the library loads in
		# the background (see startBusy/stopBusy in DPH_ScreenHelper)
		self["busy"] = MultiPixmap()
		self["busy"].hide()
		self["busyText"] = Label()
		self["busyText"].hide()

		self["title"] = Label()
		self["grandparentTitle"] = Label()

		self["tag"] = Label()

		self["cast"] = Label()
		self["castLabel"] = Label()
		self["castLabel"].setText(_("Cast:"))

		self["shortDescription"] = ScrollLabel()

		self["subtitles"] = Label()
		self["subtitles"].setText(_("press 'Text'"))
		self["subtitlesLabel"] = Label()
		self["subtitlesLabel"].setText(_("Subtitles:"))

		self["audio"] = Label()
		self["audio"].setText(_("press 'Audio' or 'Radio'"))
		self["audioLabel"] = Label()
		self["audioLabel"].setText(_("Audio:"))

		self["info"] = Label()
		self["info"].setText(_("press 'Info'"))
		self["infoLabel"] = Label()
		self["infoLabel"].setText(_("Info:"))

		self["director"] = Label()
		self["directorLabel"] = Label()
		self["directorLabel"].setText(_("Director:"))

		self["writer"] = Label()
		self["writerLabel"] = Label()
		self["writerLabel"].setText(_("Writer:"))

		self["genre"] = Label()
		self["genreLabel"] = Label()
		self["genreLabel"].setText(_("Genre:"))

		self["year"] = Label()
		self["yearLabel"] = Label()
		self["yearLabel"].setText(_("Year:"))

		self["leafCount"] = Label()
		self["leafCountLabel"] = Label()
		self["leafCountLabel"].setText(_("Medias:"))

		self["unviewedLeafCount"] = Label()
		self["unviewedLeafCountLabel"] = Label()
		self["unviewedLeafCountLabel"].setText(_("Unseen:"))

		self["viewedLeafCount"] = Label()
		self["viewedLeafCountLabel"] = Label()
		self["viewedLeafCountLabel"].setText(_("Seen:"))

		self["childCount"] = Label()
		self["childCountLabel"] = Label()
		self["childCountLabel"].setText(_("Seasons:"))

		self["studio"] = Label()
		self["studioLabel"] = Label()
		self["studioLabel"].setText(_("Studio:"))

		self["duration"] = Label()
		self["durationLabel"] = Label()
		self["durationLabel"].setText(_("Runtime:"))

		self["backdrop"] = Pixmap()

		if self.liveTvInViews:
			self["backdrop"].hide()

		self["poster"] = Pixmap()
		self["rating_stars"] = ProgressBar()

		# media details
		self["videoCodec"] = Label()
		self["videoCodecLabel"] = Label()
		self["videoCodecLabel"].setText(_("Video Codec:"))

		self["bitrate"] = Label()
		self["bitrateLabel"] = Label()
		self["bitrateLabel"].setText(_("Bitrate:"))

		self["videoFrameRate"] = Label()
		self["videoFrameRateLabel"] = Label()
		self["videoFrameRateLabel"].setText(_("Framerate:"))

		self["audioChannels"] = Label()
		self["audioChannelsLabel"] = Label()
		self["audioChannelsLabel"].setText(_("Audio Channels:"))

		self["aspectRatio"] = Label()
		self["aspectRatioLabel"] = Label()
		self["aspectRatioLabel"].setText(_("Aspect Ratio:"))

		self["videoResolution"] = Label()
		self["videoResolutionLabel"] = Label()
		self["videoResolutionLabel"].setText(_("Resultion:"))

		self["audioCodec"] = Label()
		self["audioCodecLabel"] = Label()
		self["audioCodecLabel"].setText(_("Audio Codec:"))

		self["file"] = Label()
		self["fileLabel"] = Label()
		self["fileLabel"].setText(_("File:"))

		self["casePic"] = Pixmap()

		# Poster
		self.EXpicloadPoster = ePicLoad()
		self.posterHeight = self.viewParams["settings"]["posterHeight"]
		self.posterWidth = self.viewParams["settings"]["posterWidth"]
		self.poster_postfix = f"_poster_{self.posterWidth}x{self.posterHeight}_v2.jpg"

		# Backdrops
		self.EXpicloadBackdrop = ePicLoad()
		self.backdropHeight = self.viewParams["settings"]["backdropHeight"]
		self.backdropWidth = self.viewParams["settings"]["backdropWidth"]
		self.backdrop_postfix = f"_backdrop_{self.backdropWidth}x{self.backdropHeight}_v2.jpg"

		# now we try to enable stillPictureSupport
		if self.stillPictureEnabledInSettings and self.stillPictureEnabledInView:
			# if liveTv is not stopped on startup we have to do so now
			if not config.plugins.dreamplex.stopLiveTvOnStartup.value:
				self.session.nav.stopService()

			try:
				self["stillPicture"] = StillPicture(viewClass)  # this is working over an renderer
				# we use this to be able to resize the tv picture and show as backdrop
				self.loadedStillPictureLib = True

			except Exception as ex:
				printl(f"Exception: {ex}", self, "D")
				printl("was not able to import lib for stillpictures", self, "D")

				# we need this as dummy
				self["stillPicture"] = Label()
		else:
			# we need this as dummy
			self["stillPicture"] = Label()

		# stop the busy spinner timer if the screen is closed mid-load
		self.onClose.append(self.stopBusy)

		# on layout finish we have to do some stuff
		self.onLayoutFinish.append(self.setPara)
		self.onLayoutFinish.append(self.processGuiElements)
		self.onLayoutFinish.append(self.finishLayout)
		self.onLayoutFinish.append(self.setCustomTitle)
		self.onFirstExecBegin.append(self.getViewListData)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setCustomTitle(self):
		printl("", self, "S")

		self.myTitle = _(self.libraryName)
		self.myTitle = self.myTitle[0].upper() + self.myTitle[1:]
		self.setTitle(_(self.myTitle))

		printl("", self, "C")

	#==============================================================================
	#
	#==============================================================================
	def setPara(self):
		"""
		set params for poster and backdrop via ePicLoad object
		"""
		printl("", self, "S")

		self.EXscale = (AVSwitch().getFramebufferScale())

		self.EXpicloadPoster.setPara([self["poster"].instance.size().width(), self["poster"].instance.size().height(), self.EXscale[0], self.EXscale[1], 0, 1, "#002C2C39"])
		self.EXpicloadBackdrop.setPara([self["backdrop"].instance.size().width(), self["backdrop"].instance.size().height(), self.EXscale[0], self.EXscale[1], 0, 1, "#002C2C39"])

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setListViewElementsCount(self):
		printl("", self, "S")

		self.itemsPerPage = int(self.viewParams["settings"]['itemsPerPage'])

		printl(f"self.itemsPerPage: {self.itemsPerPage}", self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getViewListData(self):
		printl("", self, "S")

		# we have to initialize here as well
		self.viewStep = 0
		self.currentEntryDataDict = {}
		self.currentIndexDict = {}
		self.currentTagTypeDict = {}

		self._load()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def bouquetUp(self):
		printl("", self, "S")

		self["shortDescription"].pageUp()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def bouquetDown(self):
		printl("", self, "S")

		self["shortDescription"].pageDown()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyOk(self):
		printl("", self, "S")

		self.onEnter()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyCancel(self):
		printl("", self, "S")

		self.onLeave()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyInfo(self):
		printl("", self, "S")

		self.showMedia = True
		self.refresh()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyMenu(self):
		printl("", self, "S")

		#self.displayOptionsMenu()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyVideo(self):
		printl("", self, "S")

		if self.serverConfig.loadExtraData.value == "1":
			#self.onEnter(loadExtraData=True)
			selection = self["listview"].getCurrent()
			media_id = selection[1]['ratingKey']
			server = selection[1]['server']

			# looking up the extras is a server round trip: off the main loop
			def work():
				return Singleton().getPlexInstance().getMediaOptionsToPlay(media_id, server, False, myType=selection[1]['tagType'], loadExtraData=True)

			def onDone(mediaOptions, error):
				if error is not None or not mediaOptions:
					printl(f"could not load extras: {error}", self, "W")
					self.session.open(MessageBox, (_("No extras found ...\n\nPress exit to return.")), MessageBox.TYPE_INFO)
					return
				count, options, extraServer = mediaOptions
				self.selectMedia(count, options, extraServer)

			runInThread(work, onDone, screen=self)

		elif self.serverConfig.loadExtraData.value == "2":
			try:
				from Plugins.Extensions.YTTrailer.plugin import YTTrailer
				ytTrailer = YTTrailer(self.session)
				ytTrailer.showTrailer(encodeThat(self.details.get("title", " ")))
			except Exception:
				printl("YTTrailer not found", self, "D")

		printl("", self, "C")

	#===========================================================
	#
	#===========================================================
	def selectMedia(self, count, options, server):
		printl("", self, "S")

		#if we have two or more extras then present a screen
		self.options = options
		self.server = server
		if not self.options:
			self.session.open(MessageBox, (_("No extras found ...\n\nPress exit to return.")), MessageBox.TYPE_INFO)
		else:
			if count > 1:
				printl("we have more than one playable part ...", self, "I")
				indexCount = 0
				functionList = []

				for items in self.options:
					printl(f"item: {items}", self, "D")
					if items[1] is not None:
						name = items[1].split('/')[-1]
						url = items[0]
						ratingKey = items[5]

					printl(f"name {name}", self, "D")
					functionList.append((name, indexCount, url, ratingKey))
					indexCount += 1

				self.session.openWithCallback(self.setSelectedMedia, ChoiceBox, title=_("Select media to play"), list=functionList)

			else:
				# a single extra (the usual case: one trailer) never played
				# because setSelectedMedia() bailed out on choice=None
				items = self.options[0]
				self.setSelectedMedia((items[1], 0, items[0], items[5]))

			printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def setSelectedMedia(self, choice=None):
		printl("", self, "S")
		from .DP_Player import DP_Player  # the player loads the whole info bar of enigma2, so only when something is played
		printl(f"choice: {choice}", self, "D")

		if choice is not None:
			http = self.plexInstance.http
			if str(choice[2]).startswith("http"):
				# cloud-hosted extras come with an absolute URL already
				url = str(choice[2])
			else:
				url = f"{http}://{self.server}{choice[2]}"
			ratingKey = choice[3]

			printl(f"url: {url}", self, "D")
			printl(f"ratingKey: {ratingKey}", self, "D")
			isExtraData = ratingKey, url

			url = f"{http}://{self.server}/library/metadata/{ratingKey}"
			listViewList, mediaContainer = self.plexInstance.getMoviesFromSection(url)
			autoPlayMode = False
			resumeMode = False  # this is always false because we are in extradata here
			playbackMode = str(1)  # because we are a trailer we override to streamed self.serverConfig.playbackType.value
			currentIndex = 0
			libraryName = "Mixed"
			forceResume = False

			self.session.open(DP_Player, listViewList, currentIndex, libraryName, autoPlayMode, resumeMode, playbackMode, forceResume=forceResume, isExtraData=isExtraData)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def myCallback(self, stillPlaying):
		printl("", self, "S")

		if stillPlaying[0]:  # Bool
			self.sessionData = stillPlaying[1]  # is list with data
			currentIndex = int(self.sessionData[3])
			self["listview"].setIndex(currentIndex)
			self.refreshEntryViewState(currentIndex)
			self.refresh()

		else:
			self.sessionData = False
			# the player already reported the final position to the PMS, so
			# re-read the played item and refresh its seen/unseen marker
			self.refreshEntryViewState()
			if not config.plugins.dreamplex.stopLiveTvOnStartup.value and self.liveTvInViews:
				self.restoreLiveTv()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def refreshEntryViewState(self, index=None):
		"""
		Re-fetch the metadata of a single list entry and patch its
		seen/started/unseen marker in place: one request, no full section
		reload (same modifyEntry mechanic as markWatched/markUnwatched).
		"""
		printl("", self, "S")

		try:
			if index is None:
				index = self["listview"].getIndex()
			index = int(index)
			entry = self.listViewList[index]
			entryData = entry[1]

			if "ratingKey" not in entryData or "server" not in entryData:
				printl("no ratingKey/server in entry, skipping marker refresh", self, "D")
				printl("", self, "C")
				return

			plexInstance = Singleton().getPlexInstance()
			url = f"{plexInstance.http}://{entryData['server']}/library/metadata/{entryData['ratingKey']}"

			# fetch off the main loop, then patch the row in the callback. The
			# callback gets the row's dict, not its index: by the time the answer
			# arrives a letter filter may have changed which row sits there.
			runInThread(lambda: plexInstance.getMoviesFromSection(url),
					lambda result, error: self.applyRefreshedViewState(entryData, result, error), screen=self)

		except Exception as e:
			printl(f"could not refresh entry view state: {e}", self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def applyRefreshedViewState(self, entryData, result, error):
		printl("", self, "S")

		try:
			if error is not None:
				printl(f"could not refresh entry view state: {error}", self, "W")
				printl("", self, "C")
				return

			freshList = result[0] if result else None
			if not freshList:
				printl("", self, "C")
				return

			entry = self.findListEntry(entryData)
			if entry is None:
				# the level was left before the server answered: the row is not
				# on this screen any more, and an index would land on whatever
				# row sits there now
				printl("", self, "C")
				return

			freshEntry = freshList[0]
			freshData = freshEntry[1]

			# only carry over the watch state, the rest of entryData keeps
			# whatever the original view flow put there
			for field in ("viewCount", "viewOffset", "lastViewedAt"):
				if field in freshData:
					entryData[field] = freshData[field]
				else:
					entryData.pop(field, None)

			icons = {"seen": self.seenPic, "started": self.startedPic, "unseen": self.unseenPic}
			patched = list(entry)
			patched[3] = icons.get(str(freshEntry[3]), self.unseenPic)
			visibleIndex = self.replaceListEntry(entryData, tuple(patched))

			if visibleIndex is not None:
				# modifyEntry does not repaint the row on every skin/listbox
				# combination - rebuild the visual list like the initial load does,
				# leaving the cursor wherever the user has it now
				self.updateList(myIndex=self["listview"].getIndex())

				# the yellow button was worked out before this answer arrived
				if self.selection is not None and self.selection[1].get("tagType") != "Directory":
					self.handleViewStateInformation()

			# the pickle cache of this section is stale now
			self.forceUpdate = True
		except Exception as e:
			printl(f"could not refresh entry view state: {e}", self, "W")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def findListEntry(self, entryData):
		"""The row of this level holding this very entryData dict, or None.

		Looked up in the unfiltered list, which has every row of the level
		whatever the letter filter shows. Matched by identity: indices differ
		between the filtered and the unfiltered list, and an index captured
		earlier may point at another row by now.
		"""
		for row in self.beforeFilterListViewList or []:
			if row[1] is entryData:
				return row

		return None

	#===========================================================================
	#
	#===========================================================================
	def replaceListEntry(self, entryData, newEntry):
		"""Put newEntry in place of the row holding this very entryData dict,
		in the list on screen AND in the unfiltered one.

		With a letter filter active they are different lists - filter() builds
		the one on screen out of beforeFilterListViewList - so replacing the
		row in the visible list only left the unfiltered one with the old
		tuple: clearing the filter brought the old watch icon back, while the
		dict inside, shared by both rows, already said otherwise. Without a
		filter both names point at the same list, patched once.

		Returns the row's index in the list on screen, or None when the
		filter hides it.
		"""
		lists = [self.listViewList]
		if self.beforeFilterListViewList is not self.listViewList:
			lists.append(self.beforeFilterListViewList)

		visibleIndex = None
		for rows in lists:
			if rows is None:
				continue
			for index, row in enumerate(rows):
				if row[1] is entryData:
					rows[index] = newEntry
					if rows is self.listViewList:
						visibleIndex = index
					break

		return visibleIndex

	#===========================================================================
	#
	#===========================================================================
	def onKeyAudio(self):
		printl("", self, "S")

		self.displayAudioMenu()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyText(self):
		printl("", self, "S")

		self.displaySubtitleMenu()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyLeft(self):
		printl("", self, "S")

		self.onPreviousPage()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyRight(self):
		printl("", self, "S")

		self.onNextPage()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyUp(self):
		printl("", self, "S")

		self.onPreviousEntry()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyDown(self):
		printl("", self, "S")

		self.onNextEntry()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyRed(self):
		printl("", self, "S")

		func = self.getColorFunction("red", self.currentFunctionLevel)
		if func:
			func()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def initColorFunctions(self):
		printl("", self, "S")

		self.setColorFunction(color="red", level="1", functionList=("", self.togglePlayMode))
		self.setColorFunction(color="green", level="1", functionList=("", self.toggleResumeMode))
		self.setColorFunction(color="yellow", level="1", functionList=("", self.executeLibraryFunction))  # name is empty because we set it dynamical
		# the mode name has to stay OUT of the msgid: concatenating it in built
		# a key like "playback mode 'Transcoded'" that no catalogue can hold,
		# so the label showed an English wrapper around a translated value -
		# "playback mode 'Transcodificado'". A label in two languages at once
		# is the signature of this bug. (Found by the DreamFin fork.)
		self.setColorFunction(color="blue", level="1", functionList=(_("playback mode '%s'") % self.playbackModes[self.configuredPlaybackMode][1], self.togglePlaybackMode))

		self.setColorFunction(color="red", level="2", functionList=(_("View '") + str(self.currentViewName) + " '", self.onToggleView))
		self.setColorFunction(color="green", level="2", functionList=("", self.toggleFastScroll))  # name is empty because we set it dynamical
		self.setColorFunction(color="yellow", level="2", functionList=(_("refresh Library"), self.initiateRefresh))
		self.setColorFunction(color="blue", level="2", functionList=(_("show 'Details'"), self.toggleDetails))

		self.setColorFunction(color="red", level="3", functionList=(_("Server Settings"), self.showServerSettings))
		self.setColorFunction(color="green", level="3", functionList=(_("Plex Settings"), self.showGeneralSettings))
		self.setColorFunction(color="yellow", level="3", functionList=(_("delete Medias"), self.deleteMedias))
		self.setColorFunction(color="blue", level="3", functionList=(_("use for Mapping"), self.useForMappingHelper))

		self.setColorFunction(color="red", level="4", functionList=("", self.leaveFilterMode))  # name is empty because we set it dynamical
		self.setColorFunction(color="green", level="4", functionList=None)
		self.setColorFunction(color="yellow", level="4", functionList=None)
		self.setColorFunction(color="blue", level="4", functionList=None)

		self.alterColorFunctionNames(level="1")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def deleteMedias(self):
		printl("", self, "S")
		from os import remove

		remove(self.whatPoster)
		remove(self.whatBackdrop)

		text = "Successfully removed images!"
		self.session.open(MessageBox, _("\n%s") % text, MessageBox.TYPE_INFO)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def useForMappingHelper(self):
		"""Looks for the selected file on the receiver, which can take a while."""
		remotePath = self["file"].getText()
		fileName = remotePath.replace("\\", "/").split("/")[-1]
		self.startBusy()
		runInThread(lambda: self.searchForLocalFile(fileName), lambda localPath, error: self.onLocalFileSearched(remotePath, localPath), screen=self)

	#===========================================================================
	#
	#===========================================================================
	def onLocalFileSearched(self, remotePath, localPath):
		from .DP_Mappings import DPS_MappingsEntryList
		self.stopBusy()

		if localPath is not None:
			remotePath, localPath = self.reduceMappings(remotePath, localPath)
			serverID = self.serverConfig.id.value
			self.location = join(config.plugins.dreamplex.configfolderpath.value, "mountMappings")
			tree = getXmlContent(self.location)

			if tree is not None and self.checkForDuplicateMapping(serverID, tree, remotePath, localPath):
				mappingsObject = DPS_MappingsEntryList([], serverID, tree)
				mappingsObject.buildList()  # knows the last number afterwards
				mappingsObject.addNewMapping(remotePath, localPath)
				text = _("Mapping added successfully.\n\nRemote path: %s\nLocal path: %s") % (remotePath, localPath)
			else:
				text = _("This mapping exists already.\n\nRemote path: %s\nLocal path: %s") % (remotePath, localPath)
		else:
			text = _("The file was not found on the receiver.\n\nPlease check if the network drive is mounted.")

		self.session.open(MessageBox, text, MessageBox.TYPE_INFO)

	#===========================================================================
	#
	#===========================================================================
	def checkForDuplicateMapping(self, serverID, tree, currentRemotePath, currentLocalPath):
		printl("", self, "S")
		isUnique = True

		printl(f"serverID: {serverID}", self, "D")
		for server in tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(serverID):

				for mapping in server.findall('mapping'):
					remotePathPart = mapping.attrib.get("remotePathPart")
					localPathPart = mapping.attrib.get("localPathPart")

					if remotePathPart == currentRemotePath and localPathPart == currentLocalPath:
						isUnique = False

		printl("", self, "C")
		return isUnique
	#===========================================================================
	#
	#===========================================================================

	def reduceMappings(self, remotePath, localPath):
		"""Takes the folders both paths have in common off their ends."""
		separator = "\\" if "\\" in remotePath else "/"
		remoteParts, localParts = remotePath.split(separator)[:-1], localPath.split("/")[:-1]
		while len(remoteParts) > 1 and len(localParts) > 1 and remoteParts[-1] == localParts[-1]:
			remoteParts.pop()
			localParts.pop()
		return separator.join(remoteParts) + separator, "/".join(localParts) + "/"

	#===========================================================================
	#
	#===========================================================================
	def searchForLocalFile(self, fileName):
		for folder in ("/media/net", "/media/autofs", "/media/hdd", "/media", "/mnt"):
			for root, dirs, files in walk(folder):
				if fileName in files:
					return join(root, fileName)
		return None

	#===========================================================================
	#
	#===========================================================================
	def initPlayMode(self):
		printl("", self, "S")

		color = "red"

		if self.autoPlayMode:
			self[f"btn_{color}Text"].setText(_("playmode 'multi'"))
		else:
			self[f"btn_{color}Text"].setText(_("playmode 'single'"))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def togglePlayMode(self):
		printl("", self, "S")
		color = "red"

		if self.autoPlayMode:
			self.autoPlayMode = False
			self[f"btn_{color}Text"].setText(_("playmode 'single'"))
		else:
			self.autoPlayMode = True
			self[f"btn_{color}Text"].setText(_("playmode 'multi'"))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def initResumeMode(self):
		printl("", self, "S")

		color = "green"

		if self.resumeMode:
			self[f"btn_{color}Text"].setText(_("resume 'On'"))
		else:
			self[f"btn_{color}Text"].setText(_("resume 'Off'"))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def toggleResumeMode(self):
		printl("", self, "S")
		color = "green"

		if self.resumeMode:
			self.resumeMode = False
			self[f"btn_{color}Text"].setText(_("resume 'Off'"))
		else:
			self.resumeMode = True
			self[f"btn_{color}Text"].setText(_("resume 'On'"))

		# we have to reset here to force changes on the screen that are fastscroll related
		self.lastTagType = None

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def initFastScroll(self):
		printl("", self, "S")

		color = "green"
		if self.fastScroll:
			self[f"btn_{color}Text"].setText(_("fastScroll 'On'"))
		else:
			self[f"btn_{color}Text"].setText(_("fastScroll 'Off'"))
			self["info"].hide()
			self["infoLabel"].hide()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def toggleFastScroll(self):
		printl("", self, "S")

		color = "green"

		if self.fastScroll:
			self.fastScroll = False
			self[f"btn_{color}Text"].setText(_("fastScroll 'Off'"))
			self["info"].hide()
			self["infoLabel"].hide()
		else:
			self.fastScroll = True
			self[f"btn_{color}Text"].setText(_("fastScroll 'On'"))
			self["info"].show()
			self["infoLabel"].show()
			self["miniTv"].hide()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showServerSettings(self):
		printl("", self, "S")

		printl("", self, "C")
		self.session.open(DPS_Server)

	#===========================================================================
	#
	#===========================================================================
	def initPlaybackMode(self):
		printl("", self, "S")

		self.playbackModes = [("0", _("Streamed")), ("1", _("Transcoded")), ("2", _("Direct Local"))]
		self.configuredPlaybackMode = int(self.serverConfig.playbackType.value)
		self.nextPlaybackMode = self.configuredPlaybackMode
		self.lengthOfPlaybackModes = len(self.playbackModes)

		# what the player is told. Until the blue button was pressed this was
		# the class default, the placeholder "default", and the library kept
		# the mode of whatever had played before: the button said the
		# configured mode and the title played in another one
		self.playbackMode = self.configuredPlaybackMode

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def togglePlaybackMode(self):
		printl("", self, "S")

		color = "blue"

		self.nextPlaybackMode += 1

		if self.nextPlaybackMode >= self.lengthOfPlaybackModes:
			self.nextPlaybackMode = 0

		myName = self.playbackModes[self.nextPlaybackMode][1]

		self.playbackMode = self.nextPlaybackMode

		# this one was not even marked for translation
		self[f"btn_{color}Text"].setText(_("playback mode '%s'") % myName)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def initFilterMode(self):
		printl("", self, "S")
		color = "red"

		self.filterMode = True
		self["L1"].hide()
		self["L2"].hide()
		self["L3"].hide()

		self[f"btn_{color}Text"].setText(_("turn filter mode off"))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def toggleFilterMode(self, quit=False):
		printl("", self, "S")

		if self.filterMode or quit:
			self.filterMode = False
			if self.keyOneDisabled:
				self.onKey2()
			else:
				self.onKey1()  # we return to normal functions
				self["L1"].show()

			self["L2"].show()
			self["L3"].show()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def leaveFilterMode(self):
		"""The RED button of the filter mode: bring the whole list back with
		the cursor on the same entry, then turn the mode off.

		Leaving the mode used to keep the list filtered. Clearing the filter
		needs a space typed on the number keys, and where the space sits
		depends on each image's key map - on OpenATV 7.0 it is the second
		press of 1 - so there was no obvious way back to the whole list.

		Deliberately NOT part of toggleFilterMode(): onEnter() calls that on
		every OK and reads the cursor right after, to pick what to play from
		self.listViewList. Restoring the list in there would swap it between
		choosing an entry and reading the cursor, and the player would get
		another one - the family of the onLeave() bug fixed in v2.3.20.
		"""
		printl("", self, "S")

		if self.beforeFilterListViewList is not None and self.listViewList is not self.beforeFilterListViewList:
			current = self["listview"].getCurrent()

			self.listViewList = self.beforeFilterListViewList
			self["listview"].setList(self.listViewList)

			index = 0
			if current is not None:
				for position, row in enumerate(self.listViewList):
					if row[1] is current[1]:
						index = position
						break
			self["listview"].setIndex(index)

			self.refresh()

		self.toggleFilterMode()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showGeneralSettings(self):
		printl("", self, "S")

		printl("", self, "C")
		self.session.open(DPS_Settings)

	#===========================================================================
	#
	#===========================================================================
	def executeLibraryFunction(self):
		printl("", self, "S")

		if self.seen:
			self.markUnwatched()
		else:
			self.markWatched()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyRedLong(self):
		printl("", self, "S")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyYellow(self):
		printl("", self, "S")

		func = self.getColorFunction("yellow", self.currentFunctionLevel)
		if func:
			func()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyYellowLong(self):
		printl("", self, "S")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyBlue(self):
		printl("", self, "S")

		func = self.getColorFunction("blue", self.currentFunctionLevel)
		if func:
			func()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyGreen(self):
		printl("", self, "S")

		func = self.getColorFunction("green", self.currentFunctionLevel)
		if func:
			func()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey1(self, initial=False):
		printl("", self, "S")

		if not self.filterMode:
			if not self.keyOneDisabled:
				self.setLevelActive(currentLevel="1")
				self.alterColorFunctionNames(level="1")

				if not initial:
					self.refreshFunctionName()

				self.lastTagType = None

		else:
			self.onNumberKey(1)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey2(self):
		printl("", self, "S")

		if not self.filterMode:
			self.setLevelActive(currentLevel="2")
			self.alterColorFunctionNames(level="2")

			self.initFastScroll()

		else:
			self.onNumberKey(2)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey3(self):
		printl("", self, "S")

		if not self.filterMode:
			self.setLevelActive(currentLevel="3")
			self.alterColorFunctionNames(level="3")

		else:
			self.onNumberKey(3)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey4(self):
		printl("", self, "S")

		if not self.filterMode:
			self.setLevelActive(currentLevel="4")
			self.alterColorFunctionNames(level="4")

			self.initFilterMode()

		else:
			self.onNumberKey(4)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey5(self):
		printl("", self, "S")

		if not self.filterMode:
			pass

		else:
			self.onNumberKey(5)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey6(self):
		printl("", self, "S")

		if not self.filterMode:
			pass

		else:
			self.onNumberKey(6)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey7(self):
		printl("", self, "S")
		if not self.filterMode:
			pass

		else:
			self.onNumberKey(7)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey8(self):
		printl("", self, "S")
		if not self.filterMode:
			pass

		else:
			self.onNumberKey(8)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey9(self):
		printl("", self, "S")
		if not self.filterMode:
			pass

		else:
			self.onNumberKey(9)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKey0(self):
		printl("", self, "S")
		if not self.filterMode:
			pass

		else:
			self.onNumberKey(0)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyBlueLong(self):
		printl("", self, "S")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onToggleView(self):
		printl("", self, "S")

		if config.plugins.dreamplex.useBackdropVideos.value and self.loadedStillPictureLib:
			self.stopBackdropVideo()
		cause = (DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW, )
		self.leaveNow(cause)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onNextEntry(self):
		printl("", self, "S")

		# reset subtitlesList
		self.subtitlesList = None

		self.refresh()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onPreviousEntry(self):
		printl("", self, "S")

		# reset subtitlesList
		self.subtitlesList = None

		self.refresh()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onNextPage(self):
		printl("", self, "S")
		itemsTotal = self["listview"].count()
		index = self["listview"].getIndex()

		if index >= itemsTotal:
			index = itemsTotal - 1
		self["listview"].setIndex(index)

		# reset subtitlesList
		self.subtitlesList = None

		self.refresh()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onPreviousPage(self):
		printl("", self, "S")
		index = self["listview"].getIndex()

		if index < 0:
			index = 0
		self["listview"].setIndex(index)

		# reset subtitlesList
		self.subtitlesList = None

		self.refresh()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onEnter(self):
		printl("", self, "S")
		from .DP_Player import DP_Player  # the player loads the whole info bar of enigma2, so only when something is played
		self.lastTagType = None

		selection = self["listview"].getCurrent()

		# we turn off here to avoid mixed functions
		self.toggleFilterMode(quit=True)

		if selection is not None:
			entryData = selection[1]
			#context		= selection[2]
			nextContentUrl = selection[4]

			# we extend details for provide the next data location
			entryData["contentUrl"] = nextContentUrl

			self.currentViewMode = entryData['currentViewMode']
			printl(f"currentViewMode: {self.currentViewMode}", self, "D")

			# we need this for onEnter-func in child lib

			if entryData['tagType'] == "Track" or entryData['tagType'] == "Video":
				if config.plugins.dreamplex.useBackdropVideos.value and self.loadedStillPictureLib:
					self.stopBackdropVideo()

				currentIndex = self["listview"].getIndex()

				if self.sessionData and str(self.sessionData[2]) == str(self.listViewList[int(currentIndex)][1]['ratingKey']):
					self.session.openWithCallback(self.myCallback, DP_Player, self.listViewList, currentIndex, self.libraryName, self.autoPlayMode, self.resumeMode, self.playbackMode, sessionData=self.sessionData)
				else:
					if self.serverConfig.useForcedSubtitles.value and self.serverConfig.playbackType.value == "2":
						self.subtitleData = Singleton().getPlexInstance().getSelectedSubtitleDataById(entryData["server"], entryData["ratingKey"], True)  # mh : pass in forcedOnly
						printl(f"mh: setting subtitleData={self.subtitleData}", self, "D")

					self.session.openWithCallback(self.myCallback, DP_Player, self.listViewList, currentIndex, self.libraryName, self.autoPlayMode, self.resumeMode, self.playbackMode, subtitleData=self.subtitleData)

			else:
				# save index here because user moved around for sure
				self.currentIndexDict[self.viewStep] = self["listview"].getIndex()

				self.viewStep += 1
				self._load(entryData)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def toggleDetails(self):
		printl("", self, "S")

		if self.detailsPaneVisible:
			self.hideDetails()
		else:
			self.showDetails()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def hideDetails(self):
		printl("", self, "S")

		color = "blue"

		self.detailsPaneVisible = False
		self["shortDescription"].show()
		self[f"btn_{color}Text"].setText(_("show 'Details'"))

		self.toggleElementVisibilityWithLabel("videoCodec", "hide")
		self.toggleElementVisibilityWithLabel("bitrate", "hide")
		self.toggleElementVisibilityWithLabel("videoFrameRate", "hide")
		self.toggleElementVisibilityWithLabel("audioChannels", "hide")
		self.toggleElementVisibilityWithLabel("aspectRatio", "hide")
		self.toggleElementVisibilityWithLabel("videoResolution", "hide")
		self.toggleElementVisibilityWithLabel("audioCodec", "hide")
		self.toggleElementVisibilityWithLabel("file", "hide")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showDetails(self):
		printl("", self, "S")

		color = "blue"

		self.detailsPaneVisible = True
		self["shortDescription"].hide()
		self[f"btn_{color}Text"].setText(_("show 'Description'"))

		self.toggleElementVisibilityWithLabel("videoCodec")
		self.toggleElementVisibilityWithLabel("bitrate")
		self.toggleElementVisibilityWithLabel("videoFrameRate")
		self.toggleElementVisibilityWithLabel("audioChannels")
		self.toggleElementVisibilityWithLabel("aspectRatio")
		self.toggleElementVisibilityWithLabel("videoResolution")
		self.toggleElementVisibilityWithLabel("audioCodec")
		self.toggleElementVisibilityWithLabel("file")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def toggleElementVisibilityWithLabel(self, elementName, action="show"):

		if action == "show":
			self[elementName].show()
			self[f"{elementName}Label"].show()
		elif action == "hide":
			self[elementName].hide()
			self[f"{elementName}Label"].hide()

	#===========================================================================
	#
	#===========================================================================
	def onLeave(self):
		printl("", self, "S")

		# first decrease by one
		self.viewStep -= 1

		printl(f"returnTo: {self.returnTo}", self, "D")

		if self.detailsPaneVisible:
			self.hideDetails()

		if config.plugins.dreamplex.playTheme.value:
			printl("stoping theme playback", self, "D")
			if self.themeMusicIsRunning:
				self.session.nav.stopService()

		if self.viewStep >= 0:
			restoredList = self.currentEntryDataDict[self.viewStep]
			self["listview"].setList(restoredList)
			self["listview"].setIndex(self.currentIndexDict[self.viewStep])

			# The widget list and the list we hand to the player must stay in sync:
			# onEnter() indexes self.listViewList with the widget's index, so a
			# level left without restoring it plays the wrong item - or raises
			# IndexError and takes enigma2 down with it.
			self.listViewList = restoredList
			self.beforeFilterListViewList = restoredList

			if self.filterMode:
				self.toggleFilterMode(quit=True)

			self.selection = self["listview"].getCurrent()
			if self.selection is not None:
				self.details = self.selection[1]
				self.context = self.selection[2]

			if self.viewStep >= 1:
				self.leaving = False
			else:
				self.leaving = True
		else:
			self.leaveNow()

		printl("", self, "C")

	#===========================================================================
	# cause is used e.g. toggle view
	#===========================================================================
	def leaveNow(self, cause=None):
		printl("", self, "S")

		if self.loadedStillPictureLib:
			self.stopBackdropVideo()

		if self.viewStep <= 0:
			libraryMemory.setTitle(self["listview"].getCurrent())
		elif self.currentEntryDataDict.get(0):  # the other view is wanted from a season
			libraryMemory.setTitle(self.currentEntryDataDict[0][self.currentIndexDict[0]])
		libraryMemory.save()

		# this seems to be uneeded
		# if not config.plugins.dreamplex.stopLiveTvOnStartup.value and cause is None:
		# 	self.restoreLiveTv()

		if cause is not None:
			printl("", self, "C")
			self.close(cause)
		else:
			printl("", self, "C")
			self.close()

	#===========================================================================
	#
	#===========================================================================
	def _load(self, entryData=None):
		printl("", self, "S")
		printl(f"entryData: {entryData}", self, "D")

		# fetching a library can take seconds (big sections, slow or
		# unreachable server): keep it off the enigma2 main loop so the GUI
		# never freezes while we wait
		forceUpdate = self.forceUpdate
		self.forceUpdate = False

		# tell the user we are working. With a spinner (skins that ship it)
		# the caption goes under the spinner; without one, fall back to a hint
		# on the item counter so external skins still say something
		if self.getBusyWidget() is None:
			try:
				self["total"].setText(_("Loading..."))
			except Exception:
				pass
		else:
			try:
				self["busyText"].setText(_("Loading..."))
			except Exception:
				pass
		self.startBusy()

		runInThread(lambda: self.loadLibrary(entryData, forceUpdate), self.onLibraryLoaded, screen=self)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onLibraryLoaded(self, libraryDataArr, error):
		printl("", self, "S")

		# the background request is done: drop the busy spinner (updateList
		# below overwrites the "Loading..." hint with the real counter)
		self.stopBusy()

		if error is not None:
			printl(f"error while loading library: {error}", self, "E")

		if not libraryDataArr:
			printl("no library data", self, "W")
			self.session.open(MessageBox, _("\n%s") % _("No data in this section!"), MessageBox.TYPE_INFO)
			self.leaveNow()

			printl("", self, "C")
			return

		# this is the content for the list (must be tuple no dict)
		self.libraryData = libraryDataArr[0]

		# enable this only if you realy need the information for debuging
		#printl("libraryData: " + str(self.libraryData), self, "D")

		# we need to do this because since we save cache via pickle the seen pic object cant be saved anymore
		self.listViewList = self.alterViewStateInList(self.libraryData)
		self.beforeFilterListViewList = self.listViewList

		# mediaContainer on top of xml
		self.mediaContainer = libraryDataArr[1]
		printl(f"mediaContainer: {self.mediaContainer}", self, "D")

		# we save the list to be able to restore
		self.currentEntryDataDict[self.viewStep] = self.listViewList

		# now just refresh list
		self.updateList(libraryMemory.getIndex(self.listViewList) if self.viewStep == 0 else None)

		# now refresh
		self.refresh()

		# check in settings
		if self.startWithFilterMode and self.filterableContent:
			self.onKey4()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def alterViewStateInList(self, listViewList):
		printl("", self, "S")
		#printl("listViewList: " + str(listViewList), self, "S")
		newList = []
		undefinedIcon = loadPicture(f"{defaultSkinsFolderPath}/default/images/picreset.png")

		for listViewEntry in listViewList:
			viewState = str(listViewEntry[3])

			if listViewEntry is not None:
				#printl("seenVisu location: " + str(listViewEntry[3]), self, "D")
				if viewState == 'seen':
					viewState = self.seenPic

				elif viewState == 'started':
					viewState = self.startedPic

				elif viewState == 'unseen':
					viewState = self.unseenPic

				else:
					viewState = undefinedIcon

			content = (listViewEntry[0], listViewEntry[1], listViewEntry[2], viewState, listViewEntry[4])
			newList.append(content)

		printl("", self, "C")
		return newList

	#===========================================================================
	#
	#===========================================================================
	def updateList(self, myIndex=None):
		printl("", self, "S")

		self["listview"].setList(self.listViewList)
		if myIndex is not None:
			self["listview"].setIndex(myIndex)
		else:
			self["listview"].setIndex(0)

		# now we set the currentViewMode to be able to alter skin elements according to their settings in the params file
		self.selection = self["listview"].getCurrent()

		# none is possible if there is no data in the section
		if self.selection is not None:
			self.currentViewMode = self.selection[1]["currentViewMode"]
			printl(f"currentViewMode: {self.currentViewMode}", self, "D")
			self.processSubViewElements(myType=self.currentViewMode)
		else:
			text = _("No data in this section!")
			self.session.open(MessageBox, _("\n%s") % text, MessageBox.TYPE_INFO)
			self.leaveNow()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def refresh(self):
		printl("", self, "S")

		# todo we can make this as option if the new boxes have enough power to cicle through the list and showing backdrops as well fast
		# we kill a former timer to start a new one
		if self.refreshTimer is not None:
			self.refreshTimer.stop()

		# show content for selected list item
		self.selection = self["listview"].getCurrent()

		if self.selection is not None:
			printl(f"selection: {self.selection}", self, "D")
			self.tagType = self.selection[1]['tagType']
			self.type = self.selection[1]['type']

			# we are a real folder on os level
			if self.type == "Folder":
				self.isFolder = True
				if self.currentFunctionLevel == "2":
					self.hideRefreshFunction()
			else:
				self.isFolder = False
				if self.currentFunctionLevel == "2":
					self.showRefreshFunction()
			printl(f"isFolder: {self.isFolder}", self, "D")

			# we are a xml directory tag
			if self.tagType != "Directory":
				self.handleViewStateInformation()

		printl(f"fastScroll: {self.fastScroll}", self, "D")
		printl(f"self.viewParams: {self.viewParams}", self, "D")

		printl(f"showMedia: {self.showMedia}", self, "D")

		if self.selection is not None:
			self.details = self.selection[1]
			self.context = self.selection[2]
			self.showOnDisplay(self.details)
			if threeD.getMode(self.details) != threeD.OFF:
				self["threeD"].show()
			else:
				self["threeD"].hide()

			# navigation
			self.handleNavigationData()

			if not self.isFolder:
				# if we are in fastScrollMode we have to reset some screen elements
				if self.fastScroll:
					self.resetGuiElementsInFastScrollMode()
				else:
					self.initFastScroll()

				# to avoid unneeded skin changes we check here if the type is equal to the last one
				if self.tagType != self.lastTagType:
					# if we were are no folder anymore we switch back
					self.unsetFromDirectoryMode()
					if self.tagType == "Track" or self.tagType == "Video":
						self.showMediaFunctions()

				# now we go with the type related stuff like movie, music, etc.
				self._refresh()

			else:
				self.changeBackdrop = False

				# to avoid unneeded skin changes we check here if the type is equal to the last one
				if self.tagType != self.lastTagType:
					self.changePoster = True
					self.resetPoster = True
				else:
					self.changePoster = False
					self.resetPoster = False

				# if we are a folder within a specific library we switch to folder mode
				self.setToDirectoryMode()

			# we save this to avoid extensive unnessary skin changes
			self.lastTagType = self.tagType

			# depending on the settings in params we reset all images that are needed to
			self.resetCurrentImages()

			# supress changing backdrop if we want liveTv in views via settings
			if self.liveTvInViews:
				self.changeBackdrop = False

			# now go for it
			self.handlePictures()

		else:
			self["title"].setText("no data retrieved")
			self["shortDescription"].setText("no data retrieved")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def handleViewStateInformation(self):
		printl("", self, "S")

		self.seen = False
		if "viewCount" in self.selection[1]:
			if int(self.selection[1]["viewCount"]) > 0:
				self.seen = True

		if self.currentFunctionLevel == "1":
			self.refreshFunctionName()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def refreshFunctionName(self, noInit=False):
		printl("", self, "S")

		color = "yellow"

		if self.seen:
			viewStateName = "set 'Unseen'"
		else:
			viewStateName = "set 'Seen'"

		if not noInit:
			self.initPlayMode()
			self.initResumeMode()

		self[f"btn_{color}Text"].setText(viewStateName)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def _refresh(self):
		printl("", self, "S")

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def setDuration(self):
		printl("", self, "S")

		duration = str(self.details.get("duration", " - "))

		if duration == " - ":
			self["duration"].setText(duration)
		else:
			self["duration"].setText(durationToTime(duration))

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def setMediaFunctions(self):
		printl("", self, "S")

		if self.context is not None:
			# lets set the urls for context functions of the selected entry
			self.seenUrl = self.context.get("watchedURL", None)
			self.unseenUrl = self.context.get("unwatchURL", None)
			self.deleteUrl = self.context.get("deleteURL", None)
			self.refreshUrl = self.context.get("libraryRefreshURL", None)
			printl(f"seenUrl: {self.seenUrl}", self, "D")
			printl(f"unseenUrl: {self.unseenUrl}", self, "D")
			printl(f"deleteUrl: {self.deleteUrl}", self, "D")
			printl(f"refreshUrl: {self.refreshUrl}", self, "D")

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def unsetFromDirectoryMode(self):
		printl("", self, "S")

		# we need those for fastScroll
		# this prevents backdrop load on next item
		self.showMedia = False
		self.changeBackdrop = True

		self["backdrop"].show()

		if self.miniTvInUse:
			self["miniTv"].show()
		if self.lastTagType == "Directory":
			self.toggleElementVisibilityWithLabel("audio")
			self.toggleElementVisibilityWithLabel("subtitles")
			self.toggleElementVisibilityWithLabel("genre")
			self.toggleElementVisibilityWithLabel("duration")
			self.toggleElementVisibilityWithLabel("year")

		printl("", self, "C")
	#===============================================================================
	#
	#===============================================================================

	def setToDirectoryMode(self):
		printl("", self, "S")

		if self.tagType != self.lastTagType or self.tagType is None:
			for element in self.noneDirectoryElementsList:
				try:
					self.toggleElementVisibilityWithLabel(element, "hide")
				except Exception:
					pass

			self.hideMediaFunctions()
			self.hideMediaPixmaps()

			if self.miniTvInUse:
				self["miniTv"].hide()

		self["title"].setText("Directory")
		self["tag"].setText("Name:")
		title = self.details.get("title", " ")
		title = title
		self["shortDescription"].setText(title)

		self.whatPoster = f"{defaultSkinsFolderPath}/default/images/cover-movie-fs8.png"
		self["poster"].show()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def showVideoDetails(self):
		printl("", self, "S")

		self.toggleElementVisibilityWithLabel("writer")
		self.toggleElementVisibilityWithLabel("director")
		self.toggleElementVisibilityWithLabel("cast")

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def hideVideoDetails(self):
		printl("", self, "S")

		self.toggleElementVisibilityWithLabel("writer", "hide")
		self.toggleElementVisibilityWithLabel("director", "hide")
		self.toggleElementVisibilityWithLabel("cast", "hide")

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def hideRefreshFunction(self):
		printl("", self, "S")

		self["btn_yellow"].hide()
		self["btn_yellowText"].hide()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def showRefreshFunction(self):
		printl("", self, "S")

		self["btn_yellow"].show()
		self["btn_yellowText"].show()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def hideMediaPixmaps(self):
		printl("", self, "S")

		self["rating_stars"].hide()
		self["codec"].hide()
		self["aspect"].hide()
		self["resolution"].hide()
		self["rated"].hide()
		self["sound"].hide()
		self["soundchannels"].hide()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def handlePictures(self):
		printl("", self, "S")

		# now lets switch images
		if self.changePoster:
			self.showPoster()

		if not self.fastScroll or self.showMedia:
			if self.changeBackdrop:
				# check if showiframe lib loaded ...
				if self.loadedStillPictureLib and "ratingKey" in self.details:
					printl(f"self.loadedStillPictureLib: {self.loadedStillPictureLib}", self, "D")

					#first we need to remove the file extension
					myFileWoExtension = self.whatBackdrop[:-4]

					# now add the m1v file extension
					backdropMovie = f"{myFileWoExtension}.m1v"

					if self.skinResulution != "HD":
						new_backdrop_postfix = "_backdrop_1920x1080_v2"
					else:
						new_backdrop_postfix = "_backdrop_1280x720_v2"

					backdropMovie = backdropMovie.replace(self.backdrop_postfix[:-4], new_backdrop_postfix)
					printl(f"backdropMovie: {backdropMovie}", self, "D")

					# check if the backdrop m1v exists
					if os.access(backdropMovie, os.F_OK):
						printl("yes", self, "D")
						self["miniTv"].show()
						self["stillPicture"].setStillPicture(backdropMovie)
						self["backdrop"].hide()
						self.usedStillPicture = True
					else:
						printl("no", self, "D")
						self["miniTv"].hide()
						self["backdrop"].show()

						self["stillPicture"].finishStillPicture()

						# if not handle as normal backdrop
						self.handleBackdrop()

				else:
					# if not handle as normal backdrop
					self.handleBackdrop()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def hideMediaFunctions(self):
		printl("", self, "S")

		self["btn_red"].hide()
		self["btn_redText"].hide()
		self["btn_yellow"].hide()
		self["btn_yellowText"].hide()
		self["btn_blue"].hide()
		self["btn_blueText"].hide()
		self["btn_green"].hide()
		self["btn_greenText"].hide()

		self.keyOneDisabled = True
		if not self.filterMode:
			self.onKey2()
		self["L1"].hide()
		#self["L2"].hide()
		#self["L3"].hide()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def showMediaFunctions(self):
		printl("", self, "S")

		self["btn_red"].show()
		self["btn_redText"].show()
		self["btn_yellow"].show()
		self["btn_yellowText"].show()
		self["btn_blue"].show()
		self["btn_blueText"].show()
		self["btn_green"].show()
		self["btn_greenText"].show()

		self.keyOneDisabled = False
		if not self.filterMode:
			self.onKey1()
			self["L1"].show()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def handleBackdrop(self):
		printl("", self, "S")

		self.usedStillPicture = False

		printl("showing backdrop with timeout ...", self, "D")
		# we use this to give enough time to jump through the list before we start encoding pics and reading all the data that have to be switched = SPEEDUP :-)
		self.refreshTimer = eTimer()
		self.refreshTimer.callback.append(self.showBackdrop)
		self.refreshTimer.start(500, True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def handleNavigationData(self):
		printl("", self, "S")

		itemsPerPage = self.itemsPerPage
		itemsTotal = self["listview"].count()

		# whole pages, so // on both: with / Python 3 keeps the decimals, and
		# the lower half of every page was counted as the next one ("3/2")
		pageTotal = (itemsTotal + itemsPerPage - 1) // itemsPerPage
		pageCurrent = self["listview"].getIndex() // itemsPerPage + 1

		# numbers are not translatable: these asked gettext for "9" and "1/9"
		self["total"].setText(str(itemsTotal))
		self["pagination"].setText(f"{pageCurrent}/{pageTotal}")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def displayOptionsMenu(self):
		printl("", self, "S")

		functionList = []

		if self.details is not None and self.details.get("tagType") in ("Video", "Track"):
			functionList.append((_("Play this list in random order"), Plugin("View", fnc=self.playShuffled), ))
		functionList.append((_("Mark media unwatched"), Plugin("View", fnc=self.markUnwatched), ))
		functionList.append((_("Mark media watched"), Plugin("View", fnc=self.markWatched), ))
		functionList.append((_("Initiate Library refresh"), Plugin("View", fnc=self.initiateRefresh), ))
		#functionList.append((_("Delete media from Library"), Plugin("View", fnc=self.deleteFromLibrary), ))

		self.session.openWithCallback(self.displayOptionsMenuCallback, ChoiceBox, title=_("Media Functions"), list=functionList)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def playShuffled(self):
		from .DP_Player import DP_Player  # see onEnter()
		titles = [x for x in self.listViewList if x[1].get("tagType") in ("Video", "Track")]
		shuffle(titles)
		self.session.openWithCallback(self.onShuffledClosed, DP_Player, titles, 0, self.libraryName, True, False, self.playbackMode)

	#===========================================================================
	#
	#===========================================================================
	def onShuffledClosed(self, stillPlaying):
		if stillPlaying[0]:  # its position belongs to the other order, there is no way back into it
			self.session.nav.stopService()
		self.myCallback((False, ))

	#===========================================================================
	#
	#===========================================================================
	def displayOptionsMenuCallback(self, choice):
		printl("", self, "S")

		if choice is None or choice[1] is None:
			printl("choice: None - we pressed exit", self, "D")
			return

		printl(f"choice: {choice[1]}", self, "D")

		if choice[1].fnc:
			printl("5", self, "D")
			choice[1].fnc()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getSubtitleList(self):
		printl("", self, "S")

		if self.subtitlesList is None:
			selection = self["listview"].getCurrent()

			self.media_id = selection[1]['ratingKey']
			self.server = selection[1]['server']

			self.subtitlesList = Singleton().getPlexInstance().getSubtitlesById(self.server, self.media_id)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def choiceBoxHeading(self, text):
		"""What to hand a ChoiceBox so that the window is headed with text,
		where this image's ChoiceBox takes a heading of its own.

		OpenATV up to 7.2 heads the window with its own "Choice Box" unless
		told otherwise - in Spanish that image words it "Elige receptor" - and
		puts the first line of the title underneath. From 7.6 on the first line
		of the title is the heading and this is passed over. An image whose
		ChoiceBox knows no such argument gets none, so that it does not answer
		with a TypeError."""
		try:
			code = ChoiceBox.__init__.__code__
			if "windowTitle" in code.co_varnames[:code.co_argcount]:
				return {"windowTitle": text}
		except Exception:
			pass
		return {}

	#===========================================================================
	#
	#===========================================================================
	def displaySubtitleMenu(self):
		printl("", self, "S")

		self.getSubtitleList()

		functionList = []

		for item in self.subtitlesList:
			languageText = item.get('language')
			languageText = languageText
			myFormat = item.get("myFormat", None)
			if myFormat:
				formatText = f" ({myFormat})"
			else:
				formatText = ""

			forced = item['forced']
			if forced:
				forcedText = " forced"
			else:
				forcedText = ""

			selected = item.get('selected', None)
			if selected:
				enabledText = " => enabled"
			else:
				enabledText = ""

			name = languageText + formatText + forcedText + enabledText

			sub_id = item.get('id', "")
			languageCode = item.get('languageCode', "")
			part_id = item.get('partid', "")

			functionList.append((name, self.media_id, languageCode, sub_id, self.server, part_id, selected))

		selection = 0
		for i in range(len(functionList)):
			if functionList[i][6] == "1":
				selection = i
				break

		self.session.openWithCallback(self.displaySubtitleMenuCallback, ChoiceBox, title=_("Subtitle Functions\n\nPlease take note that switching the subtitles here will take only effect if you use direct local or transcoding!"), list=functionList, selection=selection, **self.choiceBoxHeading(_("Subtitles")))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def displayAudioMenu(self):
		printl("", self, "S")

		selection = self["listview"].getCurrent()

		media_id = selection[1]['ratingKey']
		server = selection[1]['server']

		functionList = []

		audioList = Singleton().getPlexInstance().getAudioById(server, media_id)

		for item in audioList:

			selected = item.get('selected', "")
			name = item.get('language')
			name = name
			if selected == "1":
				name = f"{name} [Currently Enabled]"

			stream_id = item.get('id', "")
			languageCode = item.get('languageCode', "")
			part_id = item.get('partid', "")

			functionList.append((name, media_id, languageCode, stream_id, server, part_id, selected))

		selection = 0
		for i in range(len(functionList)):
			if functionList[i][6] == "1":
				selection = i
				break

		self.session.openWithCallback(self.displayAudioMenuCallback, ChoiceBox, title=_("Audio Functions\n\nPlease take note that switching the language here will take only effect if you enable transcoding!"), list=functionList, selection=selection, **self.choiceBoxHeading(_("Audio tracks")))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def markUnwatched(self):
		printl("", self, "S")
		self.forceUpdate = True

		# tell the server in the background: the icon is patched locally
		# anyway, so there is no reason to freeze the GUI for the answer
		fireAndForget(lambda url=self.unseenUrl: Singleton().getPlexInstance().doRequest(url))

		currentIndex = self["listview"].getIndex()
		currentSelection = self["listview"].getCurrent()
		myList = list(currentSelection)
		myList[3] = self.unseenPic
		myList[1]["viewCount"] = 0
		# in the unfiltered list too, or clearing a letter filter brings
		# the old icon back
		self.replaceListEntry(myList[1], tuple(myList))
		# modifyEntry does not repaint the row everywhere, rebuild the list
		self.updateList(myIndex=currentIndex)

		self.seen = False

		self.refreshFunctionName(noInit=True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def markWatched(self):
		printl("", self, "S")
		self.forceUpdate = True

		# tell the server in the background: the icon is patched locally
		# anyway, so there is no reason to freeze the GUI for the answer
		fireAndForget(lambda url=self.seenUrl: Singleton().getPlexInstance().doRequest(url))

		currentIndex = self["listview"].getIndex()
		currentSelection = self["listview"].getCurrent()
		myList = list(currentSelection)
		myList[3] = self.seenPic
		myList[1]["viewCount"] = 1
		# in the unfiltered list too, or clearing a letter filter brings
		# the old icon back
		self.replaceListEntry(myList[1], tuple(myList))
		# modifyEntry does not repaint the row everywhere, rebuild the list
		self.updateList(myIndex=currentIndex)

		self.seen = True

		self.refreshFunctionName(noInit=True)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def initiateRefresh(self):
		printl("", self, "S")
		self.forceUpdate = True

		if not self.isFolder:
			# the server rescans asynchronously anyway, we do not wait for it
			fireAndForget(lambda url=self.refreshUrl: Singleton().getPlexInstance().doRequest(url))
			self.getViewListData()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def deleteFromLibrary(self):
		printl("", self, "S")

		self.session.openWithCallback(self.executeLibraryDelete, MessageBox, _("Are you sure?"), MessageBox.TYPE_YESNO)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def executeLibraryDelete(self, confirm):
		printl("", self, "S")

		if confirm:
			# the list may only be reloaded once the delete went through
			def onDeleted(result, error):
				if error is not None:
					printl(f"delete failed: {error}", self, "E")
				self.getViewListData()

			runInThread(lambda url=self.deleteUrl: Singleton().getPlexInstance().doRequest(url), onDeleted, screen=self)
		else:
			self.session.open(MessageBox, _("Deleting aborted!"), MessageBox.TYPE_INFO)

		printl("", self, "C")

	#===========================================================================
	# choice = name, media_id, languageCode, stream_id, server, part_id, selected
	#===========================================================================
	def displayAudioMenuCallback(self, choice):
		printl("", self, "S")

		if choice is None or choice[1] is None:
			return

		printl(f"choice{choice}", self, "D")

		Singleton().getPlexInstance().setAudioById(choice[4], choice[3], choice[5])

		printl("", self, "C")

	#===========================================================================
	# choice = name, media_id, languageCode, stream_id, server, part_id, selected
	#===========================================================================
	def displaySubtitleMenuCallback(self, choice):
		printl("", self, "S")

		if choice is None or choice[1] is None:
			return

		printl(f"choice{choice}", self, "D")

		Singleton().getPlexInstance().setSubtitleById(choice[4], choice[3], choice[5])

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def startThemePlayback(self):
		printl("", self, "S")

		if self.lastPlayedTheme != self.details["theme"]:
			printl("start pĺaying theme", self, "D")
			theme = self.details["theme"]
			server = self.details["server"]
			accessToken = Singleton().getPlexInstance().get_aTokenForServer(server)
			http = Singleton().getPlexInstance().http
			printl(f"theme: {theme}", self, "D")
			url = f"{http}://{server}{theme}{accessToken}"
			sref = f"4097:0:0:0:0:0:0:0:0:0:{quote_plus(url)}"
			printl(f"sref: {sref}", self, "D")
			self.session.nav.stopService()
			self.session.nav.playService(eServiceReference(sref))
			self.themeMusicIsRunning = True
			self.lastPlayedTheme = self.details["theme"]
		else:
			printl("not starting theme for the same show again", self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showPoster(self, forceShow=False):
		printl("", self, "S")

		if forceShow:
			if self.whatPoster is not None:

				self.EXpicloadPoster.startDecode(self.whatPoster, 0, 0, False)

				ptr = self.EXpicloadPoster.getData()

				if ptr is not None:
					self["poster"].instance.setPixmap(ptr)

		elif self.usePicCache:
			if fileExists(self.whatPoster):

				if self.whatPoster is not None:

					self.EXpicloadPoster.startDecode(self.whatPoster, 0, 0, False)

					ptr = self.EXpicloadPoster.getData()

					if ptr is not None:
						self["poster"].instance.setPixmap(ptr)

			else:
				self.downloadPoster()
		else:
			self.downloadPoster()

		printl("", self, "C")
		return

	#===========================================================================
	#
	#===========================================================================
	def showBackdrop(self, forceShow=False):
		printl("", self, "S")

		if forceShow:
			if self.whatBackdrop is not None:

				self.EXpicloadBackdrop.startDecode(self.whatBackdrop, 0, 0, False)

				ptr = self.EXpicloadBackdrop.getData()

				if ptr is not None:
					self["backdrop"].instance.setPixmap(ptr)

		elif self.usePicCache:
			if fileExists(self.whatBackdrop):

				if self.whatBackdrop is not None:

					self.EXpicloadBackdrop.startDecode(self.whatBackdrop, 0, 0, False)

					ptr = self.EXpicloadBackdrop.getData()

					if ptr is not None:
						self["backdrop"].instance.setPixmap(ptr)

			else:
				self.downloadBackdrop()
		else:
			self.downloadBackdrop()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def resetCurrentImages(self):
		printl("", self, "S")

		ptr = f"{defaultSkinsFolderPath}/default/images/picreset.png"

		if self.viewParams["elements"]["poster"]["visible"]:
			if self.resetPoster:
				self["poster"].instance.setPixmapFromFile(ptr)

		if self.viewParams["elements"]["backdrop"]["visible"] and not self.usedStillPicture:
			if self.resetBackdrop:
				self.resetBackdropImage()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onPosterLoaded(self, target, error):
		# the selection may have moved on meanwhile
		if error is None and target == self.whatPoster:
			self.showPoster(forceShow=True)

	#===========================================================================
	#
	#===========================================================================
	def onBackdropLoaded(self, target, error):
		if error is None and target == self.whatBackdrop:
			self.showBackdrop(forceShow=True)

	#===========================================================================
	#
	#===========================================================================
	def downloadPoster(self):
		printl("", self, "S")
		printl(f"self.posterWidth:{self.posterWidth}", self, "D")
		printl(f"self.posterHeight:{self.posterHeight}", self, "D")
		printl(f"self.poster_postfix:{self.poster_postfix}", self, "D")
		printl(f"self.image_prefix:{self.image_prefix}", self, "D")

		if "thumb" in self.details:
			if self.details["thumb"] != "":
				download_url = self.details["thumb"]
				download_url = download_url.replace('&width=999&height=999', f"&width={self.posterWidth}&height={self.posterHeight}")
				printl(f"download url: {download_url}", self, "D")
				printl("starting download", self, "D")
				authHeader = self.plexInstance.get_hTokenForServer(self.details["server"])
				printl(f"header: {authHeader}", self, "D")
				# an unknown server has no token
				downloadToFile(download_url, self.whatPoster, authHeader, self.onPosterLoaded, self)
			else:
				self.noPicData()
		else:
			self.noPicData()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def downloadBackdrop(self):
		printl("", self, "S")
		printl(f"self.backdropWidth:{self.backdropWidth}", self, "D")
		printl(f"self.backdropHeight:{self.backdropHeight}", self, "D")
		printl(f"self.backdrop_postfix:{self.backdrop_postfix}", self, "D")
		printl(f"self.image_prefix:{self.image_prefix}", self, "D")

		if "art" in self.details:
			if self.details["art"] != "":
				download_url = self.details["art"]
				download_url = download_url.replace('&width=999&height=999', f"&width={self.backdropWidth}&height={self.backdropHeight}")
				printl(f"download url: {download_url}", self, "D")
				printl("starting download", self, "D")
				authHeader = self.plexInstance.get_hTokenForServer(self.details["server"])
				printl(f"header: {authHeader}", self, "D")
				# an unknown server has no token
				downloadToFile(download_url, self.whatBackdrop, authHeader, self.onBackdropLoaded, self)
			else:
				self.noPicData()
		else:
			self.noPicData()

		printl("", self, "C")

	#==============================================================================
	#
	#==============================================================================
	def noPicData(self):

		printl("no pic data available", self, "D")
	#==============================================================================
	#
	#==============================================================================

	def finishLayout(self):
		"""
		adds buttons pics from xml and handles fastScrollMode function
		"""
		printl("", self, "S")

		printl(f"guiElements_key_red{self.guiElements['key_red']}", self, "D")

		# we use this for override playback mode if wanted
		self.initPlaybackMode()

		self.initColorFunctions()

		self.setLevelActive(currentLevel=1)

		if self.miniTv:
			self.initMiniTv(self.viewParams["settings"]["backdropVideoWidth"], self.viewParams["settings"]["backdropVideoHeight"])

		# we do like we pressed the button to init the right names
		self.onKey1(initial=True)

		# first we set the pics for buttons
		self["btn_red"].instance.setPixmapFromFile(self.guiElements["key_red"])
		self["btn_green"].instance.setPixmapFromFile(self.guiElements["key_green"])
		self["btn_yellow"].instance.setPixmapFromFile(self.guiElements["key_yellow"])
		self["btn_blue"].instance.setPixmapFromFile(self.guiElements["key_blue"])

		if self.libraryName == "music":
			self["casePic"].instance.setPixmapFromFile(self.guiElements["musicCase"])
			self.autoPlayMode = True
			self.resumeMode = False

		else:
			self["casePic"].instance.setPixmapFromFile(self.guiElements["videoCase"])

		if self.fastScroll:
			# if we are in fastScrollMode we remove some gui elements
			self.resetGuiElementsInFastScrollMode()

		# now we set seen/unseen pictures
		self.getSeenVisus()

		# enable audio and subtitles information if we have transcoding active
		if self.serverConfig.playbackType.value == "1":  # transcoded
			printl(f"audio: {self.viewParams['elements']['audio']}", self, "D")
			if self.viewParams["elements"]["audio"]["visible"]:
				self.toggleElementVisibilityWithLabel("audio")
			else:
				self.toggleElementVisibilityWithLabel("audio", "hide")

		if self.serverConfig.playbackType.value == "2" or self.serverConfig.playbackType.value == "1":  # direct local and transcoded
			if self.viewParams["elements"]["subtitles"]["visible"]:
				self.toggleElementVisibilityWithLabel("subtitles")
			else:
				self.toggleElementVisibilityWithLabel("subtitles", "hide")

		if not self.fastScroll:
			self["info"].hide()
			self["infoLabel"].hide()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def getSeenVisus(self):
		printl("", self, "S")

		self.seenPic = loadPicture(str(self.guiElements["seenPic"]))
		printl(f"self.seenPic: {self.seenPic}", self, "D")

		self.startedPic = loadPicture(str(self.guiElements["startedPic"]))
		printl(f"self.startedPic: {self.startedPic}", self, "D")

		self.unseenPic = loadPicture(str(self.guiElements["unseenPic"]))
		printl(f"self.unseenPic: {self.unseenPic}", self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def processGuiElements(self):
		printl("", self, "S")

		# this is always the case when the view starts the first time

		for element in self.viewParams["elements"]:
			printl(f"element:{element}", self, "D")
			visibility = self.viewParams["elements"][element]["visible"]

			self.alterGuiElementVisibility(element, visibility)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def processSubViewElements(self, myType):
		printl("", self, "S")

		printl(f"myType: {myType}", self, "D")

		# now we check if we are in a special subView with its own params
		if "subViews" in self.viewParams:
			if myType in self.viewParams["subViews"]:
				subViewParams = self.viewParams["subViews"][myType]
				printl(f"subViewParams: {subViewParams}", self, "D")

				self.viewChangeStorage[self.viewStep] = {}
				for element in subViewParams:
					printl(f"element: {element}", self, "D")
					self.viewChangeStorage[self.viewStep][element] = {}
					params = subViewParams[element]
					if "visible" in params:
						visibility = params.get("visible")
						self.viewChangeStorage[self.viewStep][element]["visible"] = not visibility
						self.alterGuiElementVisibility(element, visibility)

					if "xCoord" in params and "yCoord" in params:
						xCoord = params.get("xCoord")
						yCoord = params.get("yCoord")
						position = self[element].getPosition()
						self.viewChangeStorage[self.viewStep][element]["xCoord"] = position[0]
						self.viewChangeStorage[self.viewStep][element]["yCoord"] = position[1]
						self.alterGuiElementPosition(element, int(xCoord), int(yCoord))

				printl(f"viewChangeStorage:{self.viewChangeStorage}", self, "D")
		# it not we use the params form the main view
		else:
			pass

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def restoreElementsInViewStep(self):
		"""
		restores gui elements according to the self.viewChangeStorage dict and self.viewStep
		"""
		printl("", self, "S")
		printl(f"viewChangeStorage:{self.viewChangeStorage}", self, "D")

		# +1 is the correction for viewStep
		key = int(self.viewStep) + 1
		printl(f"key:{key}", self, "D")

		# key 0 is when we leave the view there will never be data to change ;-)
		if key != 0 and key in self.viewChangeStorage:
			subViewParams = self.viewChangeStorage[key]
			for element in subViewParams:
				printl(f"element: {element}", self, "D")
				params = subViewParams[element]
				if "visible" in params:
					visibility = params.get("visible")
					self.alterGuiElementVisibility(element, visibility)

				if "xCoord" in params and "yCoord" in params:
					xCoord = params.get("xCoord")
					yCoord = params.get("yCoord")
					self.alterGuiElementPosition(element, int(xCoord), int(yCoord))
		else:
			printl("key is 0 or not in storage ...", self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def alterGuiElementVisibility(self, element, visibility):
		printl("", self, "C")
		printl(f"element: {element}", self, "D")
		printl(f"visibility: {visibility}", self, "D")
		if visibility:
			self[element].show()
			try:
				self[f"{element}Label"].show()

				# additional changes
				if element == "backdrop":
					self[f"{element}Video"].show()

			except Exception as e:
				printl(f"Exception: {e}", self, "D")

			try:
				if element == "btn_red" or element == "green" or element == "btn_yellow" or element == "btn_blue":
					self[f"{element}Text"].show()
			except Exception as e:
				printl(f"Exception: {e}", self, "D")

		else:
			self[element].hide()
			try:
				self[f"{element}Label"].hide()

				# additional changes
				if element == "backdrop":
					self[f"{element}Video"].hide()
			except Exception as e:
				printl(f"Exception: {e}", self, "D")

			try:
				if element == "btn_red" or element == "green" or element == "btn_yellow" or element == "btn_blue":
					self[f"{element}Text"].hide()
			except Exception as e:
				printl(f"Exception: {e}", self, "D")

		printl("", self, "C")

#===========================================================================
	#
	#===========================================================================
	def alterGuiElementPosition(self, element, xCoord, yCoord):
		printl("", self, "C")

		elementPostion = self[element].getPosition()
		xElement = elementPostion[0]
		yElement = elementPostion[1]

		try:
			labelPosition = self[f"{element}Label"].getPosition()
			xLabel = labelPosition[0]
			yLabel = labelPosition[1]
			xDiff = int(xLabel) - int(xElement)
			yDiff = int(yLabel) - int(yElement)
			printl(f"xDiff: {xDiff}", self, "D")
			printl(f"yDiff: {yDiff}", self, "D")
			newX = int(xCoord) - (int(xDiff) * -1)
			newY = int(yCoord) - (int(yDiff) * -1)
			printl(f"newX: {newX}", self, "D")
			printl(f"newY: {newY}", self, "D")
			self[f"{element}Label"].setPosition(newX, newY)
		except Exception as e:
			printl(f"error: {e}", self, "D")

		printl(f"element: {element}", self, "D")
		printl(f"xCoord: {xCoord}", self, "D")
		printl(f"yCoord: {yCoord}", self, "D")

		self[element].setPosition(xCoord, yCoord)

		printl("", self, "C")
	#===========================================================================
	#
	#===========================================================================

	def resetGuiElementsInFastScrollMode(self):
		printl("", self, "S")

		# lets hide them so that fastScroll does not show up old information
		self["rating_stars"].hide()
		self["codec"].hide()
		self["aspect"].hide()
		self["resolution"].hide()
		self["rated"].hide()
		self["sound"].hide()
		self["soundchannels"].hide()

		if not self.usedStillPicture:
			self.resetBackdropImage()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def resetBackdropImage(self):
		printl("", self, "S")

		ptr = f"{defaultSkinsFolderPath}/default/images/picreset.png"
		self["backdrop"].instance.setPixmapFromFile(ptr)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def handleRatedPixmaps(self):
		# german ratings come as "de/12", "DE/FSK 12" or just "12"
		rating = self.details.get("contentRating", "").upper().replace("DE/", "").replace("FSK", "").strip(" -")
		self.showPixmapNum("rated", self.RATED_PIXMAPS.get(rating), rating)

	#===========================================================================
	#
	#===========================================================================
	def handleSoundPixmaps(self):
		media = self.details["mediaDataArr"][0]
		audio = media.get("audioCodec", "").upper()
		if audio == "DCA" and media.get("audioProfile", "").lower() in ("ma", "hra"):
			audio = "DCA-MA"
		self.showPixmapNum("sound", self.SOUND_PIXMAPS.get(audio), audio)

	#===========================================================================
	#
	#===========================================================================
	def handleSoundChannelsPixmaps(self):
		channels = self.details["mediaDataArr"][0].get("audioChannels", "")
		self.showPixmapNum("soundchannels", self.CHANNELS_PIXMAPS.get(channels), channels)

	#===========================================================================
	#
	#===========================================================================
	def handleResolutionPixmaps(self):
		resolution = self.details["mediaDataArr"][0].get("videoResolution", "").upper()
		self.showPixmapNum("resolution", self.RESOLUTION_PIXMAPS.get(resolution), resolution)

	#===========================================================================
	#
	#===========================================================================
	def handleAspectPixmaps(self):
		aspect = self.details["mediaDataArr"][0].get("aspectRatio", "")
		try:  # the server rounds to 1.33, 1.66, 1.78, 1.85, 2.20 and 2.35
			ratio = float(aspect)
			index = next(y for x, y in self.ASPECT_PIXMAPS if ratio < x)
		except ValueError:
			index = None
		self.showPixmapNum("aspect", index, aspect)

	#===========================================================================
	#
	#===========================================================================
	def handleCodecPixmaps(self):
		# we take always the first entry. later we have to chech which one is selected
		codec = self.details["mediaDataArr"][0].get("videoCodec", "").upper()
		self.showPixmapNum("codec", self.CODEC_PIXMAPS.get(codec), codec)

	#===========================================================================
	#
	#===========================================================================
	def showPixmapNum(self, name, index, value):
		"""
		Show the picture that stands for a value, or none.

		@param index: position in the "pixmaps" of the widget in the skin. A
			skin made before a picture was added has fewer of them
		"""
		count = len(getattr(self[name], "iconGlyphs", None) or self[name].pixmaps)
		if index is not None and index < count:
			self[name].setPixmapNum(index)
			self[name].show()
		else:
			if value:
				printl(f"no picture for {name}: {value}", self, "I")
			self[name].hide()

	#===========================================================================
	#
	#===========================================================================
	def handlePopularityPixmaps(self):
		printl("", self, "S")

		# rating is 0-10; the ProgressBar range is 0-100. Multiply before the
		# int() so e.g. 5.5 shows 2.75 stars instead of being truncated to 5.0.
		popularity = getRatingValue(self.details)
		self["rating_stars"].setValue(int(popularity * 10))
		self["rating_stars"].show()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getPictureInformationToLoad(self):
		printl("", self, "S")

		# if pic cache is not configured we set a name that will not exist to force download each time from server
		if not self.usePicCache:
			self.pname = "temp"
			self.bname = "temp"
			self.mediaPath = config.plugins.dreamplex.logfolderpath.value

		printl(f"bname: {self.bname}", self, "D")
		printl(f"pname: {self.pname}", self, "D")
		self.whatPoster = f"{self.mediaPath}{self.image_prefix}_{self.pname}{self.poster_postfix}"
		self.whatBackdrop = f"{self.mediaPath}{self.image_prefix}_{self.bname}{self.backdrop_postfix}"

		# FIX Wrong backdrop
		if self.currentViewType.endswith("Backdrop") and self.currentViewMode == "ShowEpisodesDirect" and self.bname != self.pname:
			alterBackdrop = f"{self.mediaPath}{self.image_prefix}_{self.pname}{self.backdrop_postfix}"
			if not os.path.exists(self.whatBackdrop) and os.path.exists(alterBackdrop):
				self.whatBackdrop = f"{self.mediaPath}{self.image_prefix}_{self.pname}{self.backdrop_postfix}"
				self.resetBackdrop = True
				self.changeBackdrop = True

		printl(f"self.whatPoster : {self.whatPoster}", self, "D")
		printl(f"self.whatBackdrop: {self.whatBackdrop}", self, "D")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showFunctions(self, visible):
		printl("", self, "S")

		self.areFunctionsHidden = visible

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def filter(self):
		printl("", self, "S")

		if self.onNumberKeyLastChar == " ":
			self["listview"].setList(self.beforeFilterListViewList)

			# we also have to reset the variable because this one is passed to player
			self.listViewList = self.beforeFilterListViewList
			# a new list starts at the top: the receiver's listbox keeps the old
			# index, cut down to the new length, which landed on an arbitrary row -
			# the last one, once RED had left the cursor deep in the whole list
			self["listview"].setIndex(0)
		else:
			# [:1], not [0]: an empty title would raise
			matching = [x for x in self.beforeFilterListViewList if x[1]["title"][:1] == self.onNumberKeyLastChar]

			# a letter no title starts with used to leave an empty list and "no
			# data retrieved" on screen; keep the list that was there instead
			if matching:
				self.listViewList = matching
				self["listview"].setList(self.listViewList)
				self["listview"].setIndex(0)

		self.refresh()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def closePlugin(self):
		printl("", self, "S")

		if config.plugins.dreamplex.useBackdropVideos.value and self.loadedStillPictureLib:
			self.stopBackdropVideo()

		super(DP_View, self).closePlugin()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def restoreLiveTv(self):
		printl("", self, "S")

		if self.liveTvInViews:
			printl("restoring liveTv", self, "D")
			self.session.nav.playService(getLiveTv())

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def stopBackdropVideo(self):
		printl("", self, "S")

		# stop the m1v playback to avoid blocking the playback of the movie
		self["stillPicture"].finishStillPicture()

		printl("", self, "C")
