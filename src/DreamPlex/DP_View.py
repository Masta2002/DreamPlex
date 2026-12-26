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
from os import remove, walk
from os.path import exists, join
from random import shuffle
from urllib.parse import quote_plus

from enigma import ePicLoad, eServiceReference, eTimer

from Components.ActionMap import HelpableActionMap
from Components.AVSwitch import AVSwitch
from Components.config import config
from Components.Label import Label
from Components.Pixmap import MultiPixmap, Pixmap
from Components.ProgressBar import ProgressBar
from Components.ScrollLabel import ScrollLabel
from Components.Sources.List import List

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox

from Tools.Directories import fileExists

from .DP_Settings import DPS_Settings
from .DP_Server import DPS_Server

from .DPH_StillPicture import StillPicture
from .DPH_Singleton import Singleton
from .DPH_ScreenHelper import DPH_ScreenHelper, DPH_MultiColorFunctions, DPH_Screen, DPH_Filter
from .DP_ViewFactory import getNoneDirectoryElements, getDefaultDirectoryElementsList, getGuiElements

from .DP_Display import ShowsOnDisplay
from .DP_Memory import libraryMemory
from .DP_Players import players
from .DP_ThreeD import threeD
from .DP_TitleMenu import TitleFunctions
from .__common__ import printl2 as printl, loadPicture, durationToTime, getLiveTv, getXmlContent, getSkinResolution, runInThread, fireAndForget, getRatingValue, downloadToFile
from .__plugin__ import Plugin
from . import _  # _ is translation
from .DP_Config import defaultSkinsFolderPath


class DP_View(ShowsOnDisplay, DPH_Screen, DPH_ScreenHelper, DPH_MultiColorFunctions, DPH_Filter, TitleFunctions):

	ON_CLOSED_CAUSE_CHANGE_VIEW = 1
	ON_CLOSED_CAUSE_SAVE_DEFAULT = 2
	ON_CLOSED_CAUSE_CHANGE_VIEW_FORCE_UPDATE = 3

	onNumberKeyLastChar = "#"
	showMedia = False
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
	seenUrl = None
	unseenUrl = None
	refreshUrl = None
	details = None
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
	changePoster = True
	changeBackdrop = True
	fastScroll = False
	viewStep = 0  # we use this to know the steps we did to store the changes form subviews
	pendingLoad = None  # the list that is on its way after an OK, EXIT drops it
	loadedStillPictureLib = False  # until we do not know if we can load the libs it will be false
	usedStillPicture = False
	refreshTimer = None  # initial value to stay agile in list of media
	selection = None  # this stores the current list entry of list

	seen = False  # the selected title
	watchStateChanged = False
	detailsPaneVisible = False  # is shortDescription or details visible
	autoPlayMode = False
	resumeMode = True
	currentFunctionLevel = "1"
	firstFunctionLevel = "1"  # of the next view, DP_LibMain sets it: the one with the key for the view stays while they are changed
	miniTvInUse = False
	chosenLevel = "1"  # by the user. In a folder level 1 is not there and 2 stands in for it
	keyOneDisabled = False
	filterMode = False
	playbackMode = "default"
	themeMusicIsRunning = False
	lastPlayedTheme = None
	filterableContent = False

	def __init__(self, viewClass, libraryName, loadLibraryFnc, viewParams):
		"""
		@param viewClass: is the screen session (eg DP_ViewShows)
		@param libraryName: movie, show, music
		@type loadLibraryFnc: is loadLibrary Function from Lib_class (eg DP_LibShows)
		@param viewParams: are the params for dynamic screen handling from skin params
		@return:
		"""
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

		self.currentEntryDataDict = {}  # viewStep: its list
		self.currentIndexDict = {}  # viewStep: where the cursor was
		self.mediaContainers = {}  # viewStep: the header of its list
		self.viewChangeStorage = {}  # viewStep: what its subView changed, as it was before

		# Initialise library list, the keys work on it before the first answer
		self.listViewList = self.beforeFilterListViewList = []
		self["listview"] = List([], True)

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
		self["videoResolutionLabel"].setText(_("Resolution:"))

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
		self.onClose.append(self.forgetSavedLists)

		# on layout finish we have to do some stuff
		self.onLayoutFinish.append(self.setPara)
		self.onLayoutFinish.append(self.processGuiElements)
		self.onLayoutFinish.append(self.finishLayout)
		self.onLayoutFinish.append(self.setCustomTitle)
		self.onFirstExecBegin.append(self.getViewListData)

	def setCustomTitle(self):
		self.setTitle(_(self.libraryName.capitalize()))  # Movies, Shows, Music, Mixed

	def setPara(self):
		"""
		set params for poster and backdrop via ePicLoad object
		"""

		self.EXscale = (AVSwitch().getFramebufferScale())

		self.EXpicloadPoster.setPara([self["poster"].instance.size().width(), self["poster"].instance.size().height(), self.EXscale[0], self.EXscale[1], 0, 1, "#002C2C39"])
		self.EXpicloadBackdrop.setPara([self["backdrop"].instance.size().width(), self["backdrop"].instance.size().height(), self.EXscale[0], self.EXscale[1], 0, 1, "#002C2C39"])

	def setListViewElementsCount(self):
		self.itemsPerPage = int(self.viewParams["settings"]['itemsPerPage'])

		printl(f"self.itemsPerPage: {self.itemsPerPage}", self, "D")

	def getViewListData(self):
		while self.viewStep > 0:  # a refresh from further down begins at the top again
			self.viewStep -= 1
			self.restoreElementsInViewStep()
		self.currentEntryDataDict = {}
		self.currentIndexDict = {}
		self.mediaContainers = {}

		self._load()

	def bouquetUp(self):
		self["shortDescription"].pageUp()

	def bouquetDown(self):
		self["shortDescription"].pageDown()

	def onKeyOk(self):
		# a second OK before the list is there would count one more level
		if self.pendingLoad is None:
			self.onEnter()

	def onKeyCancel(self):
		self.onLeave()

	def onKeyInfo(self):
		# for this title only, the next one is shown fast again
		self.showMedia = True
		self.refresh()
		self.showMedia = False

	def onKeyMenu(self):
		if self["listview"].getCurrent() is not None:  # else it is still loading
			self.displayOptionsMenu()

	def onKeyVideo(self):
		if self.serverConfig.loadExtraData.value == "1":
			selection = self["listview"].getCurrent()
			if selection is None or "ratingKey" not in selection[1]:  # still loading, or a folder
				return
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
				ytTrailer.showTrailer(self.details.get("title", " "))
			except Exception:
				printl("YTTrailer not found", self, "D")

	def selectMedia(self, count, options, server):
		# if we have two or more extras then present a screen
		self.options = options
		self.server = server
		if not self.options:
			self.session.open(MessageBox, (_("No extras found ...\n\nPress exit to return.")), MessageBox.TYPE_INFO)
		else:
			functionList = [((x[1] or _("Trailer")).split("/")[-1], index, x[0], x[5]) for index, x in enumerate(self.options)]
			if count > 1:
				self.session.openWithCallback(self.setSelectedMedia, ChoiceBox, title=_("Select media to play"), list=functionList)
			else:
				self.setSelectedMedia(functionList[0])

	def setSelectedMedia(self, choice=None):
		printl(f"choice: {choice}", self, "D")

		if choice is not None:
			plexInstance = self.plexInstance
			address = f"{plexInstance.http}://{self.server}"
			ratingKey = choice[3]
			# cloud-hosted extras come with an absolute URL already
			url = str(choice[2]) if str(choice[2]).startswith("http") else f"{address}{choice[2]}"

			def onTitle(library, error):
				if not self.execing:  # something else was opened meanwhile
					return
				if library and library[0]:
					from .DP_Player import DP_Player  # see startPlayer()
					self.themeMusicIsRunning = False
					# "1": a trailer is always streamed
					self.session.open(DP_Player, library[0], 0, "Mixed", False, False, "1", isExtraData=(ratingKey, url))
				else:
					printl(f"could not load the extra: {error}", self, "W")
					self.session.open(MessageBox, (_("No extras found ...\n\nPress exit to return.")), MessageBox.TYPE_INFO)

			runInThread(lambda: plexInstance.getMoviesFromSection(f"{address}/library/metadata/{ratingKey}"), onTitle, screen=self)

	def myCallback(self, stillPlaying):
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

	def refreshEntryViewState(self, index=None):
		"""
		Re-fetch the metadata of a single list entry and patch its
		seen/started/unseen marker in place: one request, no full section
		reload (same modifyEntry mechanic as markWatched/markUnwatched).
		"""

		try:
			if index is None:
				index = self["listview"].getIndex()
			index = int(index)
			entry = self.listViewList[index]
			entryData = entry[1]

			if not (entryData.get("ratingKey") and entryData.get("server")):
				printl("no ratingKey/server in entry, skipping marker refresh", self, "D")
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

	def applyRefreshedViewState(self, entryData, result, error):
		try:
			if error is not None:
				printl(f"could not refresh entry view state: {error}", self, "W")
				return

			freshList = result[0] if result else None
			if not freshList:
				return

			entry = self.findListEntry(entryData)
			if entry is None:
				# the level was left before the server answered: the row is not
				# on this screen any more, and an index would land on whatever
				# row sits there now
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
			self.watchStateChanged = True
		except Exception as e:
			printl(f"could not refresh entry view state: {e}", self, "W")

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

	def askAboutTitle(self, question, onAnswer):
		"""
		@param question: callable(server, ratingKey), a request to the server
		@param onAnswer: callable(server, ratingKey, answer), if nothing else was opened meanwhile
		"""
		selection = self["listview"].getCurrent()
		# a show, a season or a folder has no tracks to choose from
		if selection is not None and selection[1].get("tagType") in ("Video", "Track") and "ratingKey" in selection[1]:
			server, media_id = selection[1]["server"], selection[1]["ratingKey"]
			runInThread(lambda: question(server, media_id), lambda answer, error: onAnswer(server, media_id, answer or []) if self.execing else None, screen=self)

	def onKeyAudio(self):
		self.askAboutTitle(Singleton().getPlexInstance().getAudioById, self.displayAudioMenu)

	def onKeyText(self):
		self.askAboutTitle(Singleton().getPlexInstance().getSubtitlesById, self.displaySubtitleMenu)

	def onKeyLeft(self):
		self.onPreviousPage()

	def onKeyRight(self):
		self.onNextPage()

	def onKeyUp(self):
		self.onPreviousEntry()

	def onKeyDown(self):
		self.onNextEntry()

	def onKeyRed(self):
		func = self.getColorFunction("red", self.currentFunctionLevel)
		if func:
			func()

	def initColorFunctions(self):
		self.setColorFunction(color="red", level="1", functionList=("", self.togglePlayMode))
		self.setColorFunction(color="green", level="1", functionList=("", self.toggleResumeMode))
		self.setColorFunction(color="yellow", level="1", functionList=("", self.executeLibraryFunction))  # name is empty because we set it dynamical
		# the mode name has to stay OUT of the msgid: concatenating it in built
		# a key like "playback mode 'Transcoded'" that no catalogue can hold,
		# so the label showed an English wrapper around a translated value -
		# "playback mode 'Transcodificado'". A label in two languages at once
		# is the signature of this bug. (Found by the DreamFin fork.)
		self.setColorFunction(color="blue", level="1", functionList=(_("playback mode '%s'") % self.playbackModes[self.configuredPlaybackMode][1], self.togglePlaybackMode))

		self.setColorFunction(color="red", level="2", functionList=(_("View '%s'") % self.currentViewName, self.onToggleView))
		self.setColorFunction(color="green", level="2", functionList=("", self.toggleFastScroll))  # name is empty because we set it dynamical
		self.setColorFunction(color="yellow", level="2", functionList=(_("refresh Library"), self.initiateRefresh))
		self.setColorFunction(color="blue", level="2", functionList=(_("show 'Details'"), self.toggleDetails))

		self.setColorFunction(color="red", level="3", functionList=(_("Server Settings"), self.showServerSettings))
		self.setColorFunction(color="green", level="3", functionList=(_("Plex Settings"), self.showGeneralSettings))
		self.setColorFunction(color="yellow", level="3", functionList=(_("delete Media"), self.deleteMedias))
		self.setColorFunction(color="blue", level="3", functionList=(_("use for Mapping"), self.useForMappingHelper))

		self.setColorFunction(color="red", level="4", functionList=("", self.leaveFilterMode))  # name is empty because we set it dynamical
		self.setColorFunction(color="green", level="4", functionList=None)
		self.setColorFunction(color="yellow", level="4", functionList=None)
		self.setColorFunction(color="blue", level="4", functionList=None)

		self.alterColorFunctionNames(level="1")

	def deleteMedias(self):
		for picture in (self.whatPoster, self.whatBackdrop):
			# on a folder it is a picture of the skin
			if picture and picture.startswith(self.mediaPath) and exists(picture):
				remove(picture)

		self.session.open(MessageBox, _("\n%s") % _("Successfully removed images!"), MessageBox.TYPE_INFO)

	def useForMappingHelper(self):
		"""Looks for the selected file on the receiver, which can take a while."""
		remotePath = self["file"].getText()
		fileName = remotePath.replace("\\", "/").split("/")[-1]
		self.startBusy()
		runInThread(lambda: self.searchForLocalFile(fileName), lambda localPath, error: self.onLocalFileSearched(remotePath, localPath), screen=self)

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

	def checkForDuplicateMapping(self, serverID, tree, currentRemotePath, currentLocalPath):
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

		return isUnique

	def reduceMappings(self, remotePath, localPath):
		"""Takes the folders both paths have in common off their ends."""
		separator = "\\" if "\\" in remotePath else "/"
		remoteParts, localParts = remotePath.split(separator)[:-1], localPath.split("/")[:-1]
		while len(remoteParts) > 1 and len(localParts) > 1 and remoteParts[-1] == localParts[-1]:
			remoteParts.pop()
			localParts.pop()
		return separator.join(remoteParts) + separator, "/".join(localParts) + "/"

	def searchForLocalFile(self, fileName):
		for folder in ("/media/net", "/media/autofs", "/media/hdd", "/media", "/mnt"):
			for root, dirs, files in walk(folder):
				if fileName in files:
					return join(root, fileName)
		return None

	def initPlayMode(self):
		color = "red"

		if self.autoPlayMode:
			self[f"btn_{color}Text"].setText(_("playmode 'multi'"))
		else:
			self[f"btn_{color}Text"].setText(_("playmode 'single'"))

	def togglePlayMode(self):
		self.autoPlayMode = not self.autoPlayMode
		self.initPlayMode()

	def initResumeMode(self):
		color = "green"

		if self.resumeMode:
			self[f"btn_{color}Text"].setText(_("resume 'On'"))
		else:
			self[f"btn_{color}Text"].setText(_("resume 'Off'"))

	def toggleResumeMode(self):
		self.resumeMode = not self.resumeMode
		self.initResumeMode()

		# we have to reset here to force changes on the screen that are fastscroll related
		self.lastTagType = None

	def initFastScroll(self):
		color = "green"
		if self.fastScroll:
			self[f"btn_{color}Text"].setText(_("fastScroll 'On'"))
		else:
			self[f"btn_{color}Text"].setText(_("fastScroll 'Off'"))
			self["info"].hide()
			self["infoLabel"].hide()

	def toggleFastScroll(self):
		self.fastScroll = not self.fastScroll
		self.initFastScroll()
		if self.fastScroll:
			self["info"].show()
			self["infoLabel"].show()
			self["miniTv"].hide()

	def showServerSettings(self):
		self.session.open(DPS_Server)

	def initPlaybackMode(self):
		self.playbackModes = [("0", _("Streamed")), ("1", _("Transcoded")), ("2", _("Direct Local"))]
		self.configuredPlaybackMode = int(self.serverConfig.playbackType.value)
		self.nextPlaybackMode = self.configuredPlaybackMode
		self.lengthOfPlaybackModes = len(self.playbackModes)

		# what the player is told. Until the blue button was pressed this was
		# the class default, the placeholder "default", and the library kept
		# the mode of whatever had played before: the button said the
		# configured mode and the title played in another one
		self.playbackMode = self.configuredPlaybackMode

	def togglePlaybackMode(self):
		color = "blue"

		self.nextPlaybackMode += 1

		if self.nextPlaybackMode >= self.lengthOfPlaybackModes:
			self.nextPlaybackMode = 0

		myName = self.playbackModes[self.nextPlaybackMode][1]

		self.playbackMode = self.nextPlaybackMode

		# this one was not even marked for translation
		self[f"btn_{color}Text"].setText(_("playback mode '%s'") % myName)

	def initFilterMode(self):
		color = "red"

		self.filterMode = True
		self["L1"].hide()
		self["L2"].hide()
		self["L3"].hide()

		self[f"btn_{color}Text"].setText(_("turn filter mode off"))

	def toggleFilterMode(self, quit=False):
		if self.filterMode or quit:
			self.filterMode = False
			self.showChosenLevel()
			if not self.keyOneDisabled:
				self.lastTagType = None
				self["L1"].show()

			self["L2"].show()
			self["L3"].show()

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

	def showGeneralSettings(self):
		self.session.open(DPS_Settings)

	def executeLibraryFunction(self):
		if self.selection is None:  # the first list is still loading
			return
		if self.seen:
			self.markUnwatched()
		else:
			self.markWatched()

	def onKeyRedLong(self):
		pass

	def onKeyYellow(self):
		func = self.getColorFunction("yellow", self.currentFunctionLevel)
		if func:
			func()

	def onKeyYellowLong(self):
		pass

	def onKeyBlue(self):
		func = self.getColorFunction("blue", self.currentFunctionLevel)
		if func:
			func()

	def onKeyGreen(self):
		func = self.getColorFunction("green", self.currentFunctionLevel)
		if func:
			func()

	def showChosenLevel(self):
		"""Another list, another view or the end of the filter: the colour keys stay at the level of the user."""
		level = self.chosenLevel
		if level == "3":
			self.onKey3()
		elif level == "2" or self.keyOneDisabled:
			self.onKey2()
		else:
			self.onKey1()
		self.chosenLevel = level

	def onKey1(self, initial=False):
		if not self.filterMode:
			if not self.keyOneDisabled:
				self.chosenLevel = "1"
				self.setLevelActive(currentLevel="1")
				self.alterColorFunctionNames(level="1")

				if not initial:
					self.refreshFunctionName()

				self.lastTagType = None

		else:
			self.onNumberKey(1)

	def onKey2(self):
		if not self.filterMode:
			self.chosenLevel = "2"
			self.setLevelActive(currentLevel="2")
			self.alterColorFunctionNames(level="2")
			if self.detailsPaneVisible:
				self["btn_blueText"].setText(_("show 'Description'"))

			self.initFastScroll()

		else:
			self.onNumberKey(2)

	def onKey3(self):
		if not self.filterMode:
			self.chosenLevel = "3"
			self.setLevelActive(currentLevel="3")
			self.alterColorFunctionNames(level="3")

		else:
			self.onNumberKey(3)

	def onKey4(self):
		if not self.filterMode:
			self.setLevelActive(currentLevel="4")
			self.alterColorFunctionNames(level="4")

			self.initFilterMode()

		else:
			self.onNumberKey(4)

	def onKey5(self):
		if self.filterMode:
			self.onNumberKey(5)

	def onKey6(self):
		if self.filterMode:
			self.onNumberKey(6)

	def onKey7(self):
		if self.filterMode:
			self.onNumberKey(7)

	def onKey8(self):
		if self.filterMode:
			self.onNumberKey(8)

	def onKey9(self):
		if self.filterMode:
			self.onNumberKey(9)

	def onKey0(self):
		if self.filterMode:
			self.onNumberKey(0)

	def onKeyBlueLong(self):
		pass

	def onToggleView(self):
		self.leaveNow((DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW, ))

	# the listbox has moved the cursor already

	def onNextEntry(self):
		self.refresh()

	def onPreviousEntry(self):
		self.refresh()

	def onNextPage(self):
		self.refresh()

	def onPreviousPage(self):
		self.refresh()

	def onEnter(self):
		self.lastTagType = None

		selection = self["listview"].getCurrent()

		# we turn off here to avoid mixed functions
		self.toggleFilterMode(quit=True)

		if selection is not None:
			entryData = selection[1]
			nextContentUrl = selection[4]

			# we extend details for provide the next data location
			entryData["contentUrl"] = nextContentUrl

			self.currentViewMode = entryData['currentViewMode']
			printl(f"currentViewMode: {self.currentViewMode}", self, "D")

			# we need this for onEnter-func in child lib

			if entryData['tagType'] == "Track" or entryData['tagType'] == "Video":
				if config.plugins.dreamplex.useBackdropVideos.value and self.loadedStillPictureLib:
					self.stopBackdropVideo()

				listViewList, currentIndex = self.listViewList, self["listview"].getIndex()

				if self.sessionData and str(self.sessionData[2]) == str(entryData.get("ratingKey")):
					self.startPlayer(listViewList, currentIndex, sessionData=self.sessionData)
				elif self.serverConfig.useForcedSubtitles.value and self.serverConfig.playbackType.value == "2":
					self.askAboutTitle(
						lambda server, ratingKey: Singleton().getPlexInstance().getSelectedSubtitleDataById(server, ratingKey, True),
						lambda server, ratingKey, subtitleData: self.startPlayer(listViewList, currentIndex, subtitleData=subtitleData or None))
				else:
					self.startPlayer(listViewList, currentIndex)

			else:
				# save index here because user moved around for sure. EXIT brings
				# the whole list back, also when a letter filter is active now
				self.currentIndexDict[self.viewStep] = next((index for index, row in enumerate(self.beforeFilterListViewList) if row[1] is entryData), 0)

				self.viewStep += 1
				self._load(entryData)

	def startPlayer(self, listViewList, currentIndex, **kwargs):
		from .DP_Player import DP_Player  # the player loads the whole info bar of enigma2, so only when something is played
		self.themeMusicIsRunning = False  # the film takes its place
		self.session.openWithCallback(self.myCallback, DP_Player, listViewList, currentIndex, self.libraryName, self.autoPlayMode, self.resumeMode, self.playbackMode, **kwargs)

	def toggleDetails(self):
		if self.detailsPaneVisible:
			self.hideDetails()
		else:
			self.showDetails()

	def hideDetails(self):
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

	def showDetails(self):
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

	def toggleElementVisibilityWithLabel(self, elementName, action="show"):

		if action == "show":
			self[elementName].show()
			self[f"{elementName}Label"].show()
		elif action == "hide":
			self[elementName].hide()
			self[f"{elementName}Label"].hide()

	def onLeave(self):
		if self.pendingLoad is not None:
			# the list on the screen is still the one OK was pressed on. Shown
			# now, the answer would take the place of the level above
			self.pendingLoad = None
			self.stopBusy()

		# first decrease by one
		self.viewStep -= 1

		if self.detailsPaneVisible:
			self.hideDetails()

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
			self.mediaContainer = self.mediaContainers.get(self.viewStep, {})

			if self.filterMode:
				self.toggleFilterMode(quit=True)

			self.selection = self["listview"].getCurrent()
			if self.selection is not None:
				self.details = self.selection[1]
				self.context = self.selection[2]

		else:
			self.leaveNow()

	# cause is used e.g. toggle view
	def leaveNow(self, cause=None):
		if self.loadedStillPictureLib:
			self.stopBackdropVideo()

		if self.themeMusicIsRunning:
			self.session.nav.stopService()

		if self.viewStep <= 0:
			libraryMemory.setTitle(self["listview"].getCurrent())
		elif self.currentEntryDataDict.get(0):  # the other view is wanted from a season
			libraryMemory.setTitle(self.currentEntryDataDict[0][self.currentIndexDict[0]])
		libraryMemory.save()

		if cause is not None:
			self.close(cause)
		else:
			self.close()

	def forgetSavedLists(self):
		"""The next visit would show the marks of before."""
		if self.watchStateChanged:
			libraryMemory.forgetSavedLists()

	def _load(self, entryData=None):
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

		load = self.pendingLoad = object()
		loadLibrary = self.loadLibrary

		def onDone(libraryDataArr, error):
			if self.pendingLoad is load:  # else EXIT or a refresh came first
				self.pendingLoad = None
				self.onLibraryLoaded(libraryDataArr, error)

		runInThread(lambda: loadLibrary(entryData, forceUpdate), onDone, screen=self)

	def onLibraryLoaded(self, libraryDataArr, error):
		# the background request is done: drop the busy spinner (updateList
		# below overwrites the "Loading..." hint with the real counter)
		self.stopBusy()

		if error is not None:
			printl(f"error while loading library: {error}", self, "E")

		if not libraryDataArr or not libraryDataArr[0]:
			printl("no library data", self, "W")
			self.session.open(MessageBox, _("\n%s") % _("No data in this section!"), MessageBox.TYPE_INFO)
			if self.viewStep > 0:  # back to the list OK was pressed on
				self.onLeave()
			else:
				self.leaveNow()

			return

		# this is the content for the list (must be tuple no dict)
		self.libraryData = libraryDataArr[0]

		# we need to do this because since we save cache via pickle the seen pic object cant be saved anymore
		self.listViewList = self.alterViewStateInList(self.libraryData)
		self.beforeFilterListViewList = self.listViewList

		# mediaContainer on top of xml
		self.mediaContainer = libraryDataArr[1]
		printl(f"mediaContainer: {self.mediaContainer}", self, "D")

		# we save the list to be able to restore
		self.currentEntryDataDict[self.viewStep] = self.listViewList
		self.mediaContainers[self.viewStep] = self.mediaContainer
		self.viewChangeStorage.pop(self.viewStep, None)

		# now just refresh list
		self.updateList(libraryMemory.getIndex(self.listViewList) if self.viewStep == 0 else None)

		# now refresh
		self.refresh()

		# check in settings
		if self.startWithFilterMode and self.filterableContent:
			self.onKey4()

	def alterViewStateInList(self, listViewList):
		icons = {"seen": self.seenPic, "started": self.startedPic, "unseen": self.unseenPic}
		undefinedIcon = loadPicture(f"{defaultSkinsFolderPath}/default/images/picreset.png")
		return [(x[0], x[1], x[2], icons.get(str(x[3]), undefinedIcon), x[4]) for x in listViewList]

	def updateList(self, myIndex=None):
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

	def refresh(self):
		# todo we can make this as option if the new boxes have enough power to cicle through the list and showing backdrops as well fast
		# we kill a former timer to start a new one
		if self.refreshTimer is not None:
			self.refreshTimer.stop()

		# show content for selected list item
		self.selection = self["listview"].getCurrent()

		if self.selection is not None:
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

			# we are a xml directory tag
			if self.tagType != "Directory":
				self.handleViewStateInformation()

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
					self["info"].hide()
					self["infoLabel"].hide()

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
			self["title"].setText(_("No data in this section!"))
			self["shortDescription"].setText("")

	def handleViewStateInformation(self):
		self.seen = int(self.selection[1].get("viewCount") or 0) > 0

		if self.currentFunctionLevel == "1":
			self.refreshFunctionName()

	def refreshFunctionName(self, noInit=False):
		color = "yellow"

		viewStateName = _("set 'Unseen'") if self.seen else _("set 'Seen'")

		if not noInit:
			self.initPlayMode()
			self.initResumeMode()

		self[f"btn_{color}Text"].setText(viewStateName)

	def _refresh(self):
		pass

	def setDuration(self):
		duration = str(self.details.get("duration", " - "))

		if duration == " - ":
			self["duration"].setText(duration)
		else:
			self["duration"].setText(durationToTime(duration))

	def setMediaFunctions(self):
		# lets set the urls for context functions of the selected entry. One
		# without them must not keep those of the title before
		context = self.context or {}
		self.seenUrl = context.get("watchedURL", None)
		self.unseenUrl = context.get("unwatchURL", None)
		self.refreshUrl = context.get("libraryRefreshURL", None)

	def getMedia(self):
		"""@return: the first version of the selected title, empty for one without a file"""
		return (self.details.get("mediaDataArr") or [{}])[0]

	def setTechnicalDetails(self):
		media = self.getMedia()
		for name in ("videoCodec", "bitrate", "videoFrameRate", "audioChannels", "aspectRatio", "videoResolution", "audioCodec"):
			self[name].setText(media.get(name, " - "))
		self["file"].setText((media.get("Parts") or [{}])[0].get("file", " - "))

	def unsetFromDirectoryMode(self):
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

	def setToDirectoryMode(self):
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

		self["title"].setText(_("Directory:"))
		self["tag"].setText(_("Name:"))
		self["shortDescription"].setText(self.details.get("title", " "))

		self.whatPoster = f"{defaultSkinsFolderPath}/default/images/cover-movie-fs8.png"
		self["poster"].show()

	def hideRefreshFunction(self):
		self["btn_yellow"].hide()
		self["btn_yellowText"].hide()

	def showRefreshFunction(self):
		self["btn_yellow"].show()
		self["btn_yellowText"].show()

	def hideMediaPixmaps(self):
		self["rating_stars"].hide()
		self["codec"].hide()
		self["aspect"].hide()
		self["resolution"].hide()
		self["rated"].hide()
		self["sound"].hide()
		self["soundchannels"].hide()

	def handlePictures(self):
		# now lets switch images
		if self.changePoster:
			self.showPoster()

		if not self.fastScroll or self.showMedia:
			if self.changeBackdrop:
				# check if showiframe lib loaded ...
				if self.loadedStillPictureLib and "ratingKey" in self.details:
					# first we need to remove the file extension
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
					if exists(backdropMovie):
						self["miniTv"].show()
						self["stillPicture"].setStillPicture(backdropMovie)
						self["backdrop"].hide()
						self.usedStillPicture = True
					else:
						self["miniTv"].hide()
						self["backdrop"].show()

						self["stillPicture"].finishStillPicture()

						# if not handle as normal backdrop
						self.handleBackdrop()

				else:
					# if not handle as normal backdrop
					self.handleBackdrop()

	def hideMediaFunctions(self):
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
			self.showChosenLevel()
		self["L1"].hide()

	def showMediaFunctions(self):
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
			self.showChosenLevel()
			self["L1"].show()

	def handleBackdrop(self):
		self.usedStillPicture = False

		printl("showing backdrop with timeout ...", self, "D")
		# we use this to give enough time to jump through the list before we start encoding pics and reading all the data that have to be switched = SPEEDUP :-)
		if self.refreshTimer is None:
			self.refreshTimer = eTimer()
			self.refreshTimer.callback.append(self.showBackdrop)
		self.refreshTimer.start(500, True)

	def handleNavigationData(self):
		itemsPerPage = self.itemsPerPage
		itemsTotal = self["listview"].count()

		# whole pages, so // on both: with / Python 3 keeps the decimals, and
		# the lower half of every page was counted as the next one ("3/2")
		pageTotal = (itemsTotal + itemsPerPage - 1) // itemsPerPage
		pageCurrent = self["listview"].getIndex() // itemsPerPage + 1

		# numbers are not translatable: these asked gettext for "9" and "1/9"
		self["total"].setText(str(itemsTotal))
		self["pagination"].setText(f"{pageCurrent}/{pageTotal}")

	def displayOptionsMenu(self):
		functionList = []

		if self.details is not None and self.details.get("tagType") in ("Video", "Track"):
			functionList.append((_("Play this list in random order"), Plugin("View", fnc=self.playShuffled), ))
			if len(players.getInstalled()) > 1:
				functionList.append((_("Play with another player"), Plugin("View", fnc=self.choosePlayer), ))
		functionList.append((_("Mark media unwatched"), Plugin("View", fnc=self.markUnwatched), ))
		functionList.append((_("Mark media watched"), Plugin("View", fnc=self.markWatched), ))
		functionList.append((_("Initiate Library refresh"), Plugin("View", fnc=self.initiateRefresh), ))

		selection = self["listview"].getCurrent()
		if selection is not None:
			functionList += [(text, Plugin("View", fnc=function)) for text, function in self.getTitleFunctions(selection)]

		self.session.openWithCallback(self.displayOptionsMenuCallback, ChoiceBox, title=_("Media Functions"), list=functionList)

	def choosePlayer(self):
		self.session.openWithCallback(self.onPlayerChosen, ChoiceBox, title=_("Play with another player"), list=players.getInstalled())

	def onPlayerChosen(self, choice):
		if choice:
			self.startPlayer(self.listViewList, self["listview"].getIndex(), wantedPlayer=choice[1])

	def playShuffled(self):
		from .DP_Player import DP_Player  # see startPlayer()
		titles = [x for x in self.listViewList if x[1].get("tagType") in ("Video", "Track")]
		shuffle(titles)
		self.themeMusicIsRunning = False
		self.session.openWithCallback(self.onShuffledClosed, DP_Player, titles, 0, self.libraryName, True, False, self.playbackMode)

	def onShuffledClosed(self, stillPlaying):
		if stillPlaying[0]:  # its position belongs to the other order, there is no way back into it
			self.session.nav.stopService()
		self.myCallback((False, ))

	def displayOptionsMenuCallback(self, choice):
		if choice is None or choice[1] is None:
			printl("choice: None - we pressed exit", self, "D")
			return

		printl(f"choice: {choice[1]}", self, "D")

		if choice[1].fnc:
			choice[1].fnc()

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

	def displaySubtitleMenu(self, server, media_id, subtitlesList):
		functionList = []

		for item in subtitlesList:
			name = item.get("language")
			if item.get("myFormat"):
				name += f" ({item['myFormat']})"
			if item["forced"]:
				name += f" {_('forced')}"
			if item.get("selected"):
				name += f" => {_('enabled')}"

			functionList.append((name, media_id, item.get("languageCode", ""), item.get("id", ""), server, item.get("partid", ""), item.get("selected")))

		selection = next((index for index, x in enumerate(functionList) if x[6] == "1"), 0)

		# the players of ServiceApp start with what is chosen here
		title = _("Subtitle Functions\n\nPlease take note that switching the subtitles here will take only effect if you use direct local or transcoding!") if players.getServiceId() == players.DEFAULT else _("Subtitles")
		self.session.openWithCallback(self.displaySubtitleMenuCallback, ChoiceBox, title=title, list=functionList, selection=selection, **self.choiceBoxHeading(_("Subtitles")))

	def displayAudioMenu(self, server, media_id, audioList):
		functionList = []

		for item in audioList:
			name = item.get("language")
			if item.get("selected") == "1":
				name = f"{name} [{_('Currently Enabled')}]"

			functionList.append((name, media_id, item.get("languageCode", ""), item.get("id", ""), server, item.get("partid", ""), item.get("selected", "")))

		selection = next((index for index, x in enumerate(functionList) if x[6] == "1"), 0)

		# the players of ServiceApp start with what is chosen here
		title = _("Audio Functions\n\nPlease take note that switching the language here will take only effect if you enable transcoding!") if players.getServiceId() == players.DEFAULT else _("Audio tracks")
		self.session.openWithCallback(self.displayAudioMenuCallback, ChoiceBox, title=title, list=functionList, selection=selection, **self.choiceBoxHeading(_("Audio tracks")))

	def markUnwatched(self):
		entry = self.sendWatchState(False)
		if entry is not None:
			self.replaceListEntry(entry[1], entry)
			self.showWatchState(False)

	def markWatched(self):
		entry = self.sendWatchState(True)
		if entry is not None:
			self.replaceListEntry(entry[1], entry)
			self.showWatchState(True)

	def sendWatchState(self, isWatched):
		"""Tells the server and returns the selected row with its new icon."""
		currentSelection = self["listview"].getCurrent()
		if currentSelection is None:
			return None

		self.forceUpdate = True
		self.watchStateChanged = True

		# in the background: the icon is patched locally anyway, so there is
		# no reason to freeze the GUI for the answer
		fireAndForget(lambda url=self.seenUrl if isWatched else self.unseenUrl: Singleton().getPlexInstance().doRequest(url))

		myList = list(currentSelection)
		myList[3] = self.seenPic if isWatched else self.unseenPic
		myList[1]["viewCount"] = int(isWatched)
		return tuple(myList)

	def showWatchState(self, isWatched):
		# modifyEntry does not repaint the row everywhere, rebuild the list
		self.updateList(myIndex=self["listview"].getIndex())
		self.seen = isWatched
		self.refreshFunctionName(noInit=True)

	def initiateRefresh(self):
		self.forceUpdate = True

		if not self.isFolder:
			# the server rescans asynchronously anyway, we do not wait for it
			fireAndForget(lambda url=self.refreshUrl: Singleton().getPlexInstance().doRequest(url))
			self.getViewListData()

	# choice = name, media_id, languageCode, stream_id, server, part_id, selected
	def displayAudioMenuCallback(self, choice):
		if choice is None or choice[1] is None:
			return

		printl(f"choice{choice}", self, "D")

		fireAndForget(lambda: Singleton().getPlexInstance().setAudioById(choice[4], choice[3], choice[5]))

	# choice = name, media_id, languageCode, stream_id, server, part_id, selected
	def displaySubtitleMenuCallback(self, choice):
		if choice is None or choice[1] is None:
			return

		printl(f"choice{choice}", self, "D")

		fireAndForget(lambda: Singleton().getPlexInstance().setSubtitleById(choice[4], choice[3], choice[5]))

	def startThemePlayback(self):
		if self.lastPlayedTheme != self.details["theme"]:
			printl("start playing theme", self, "D")
			theme = self.details["theme"]
			server = self.details["server"]
			accessToken = Singleton().getPlexInstance().get_aTokenForServer(server) or ""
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

	def showPicture(self, name, loader, picture):
		if picture is not None:
			loader.startDecode(picture, 0, 0, False)
			ptr = loader.getData()
			if ptr is not None:
				self[name].instance.setPixmap(ptr)

	def showPoster(self, forceShow=False):
		if forceShow or (self.usePicCache and fileExists(self.whatPoster)):
			self.showPicture("poster", self.EXpicloadPoster, self.whatPoster)
		else:
			self.downloadPicture("thumb", self.posterWidth, self.posterHeight, self.whatPoster, self.onPosterLoaded)

	def showBackdrop(self, forceShow=False):
		if forceShow or (self.usePicCache and fileExists(self.whatBackdrop)):
			self.showPicture("backdrop", self.EXpicloadBackdrop, self.whatBackdrop)
		else:
			self.downloadPicture("art", self.backdropWidth, self.backdropHeight, self.whatBackdrop, self.onBackdropLoaded)

	def resetCurrentImages(self):
		ptr = f"{defaultSkinsFolderPath}/default/images/picreset.png"

		if self.viewParams["elements"]["poster"]["visible"]:
			if self.resetPoster:
				self["poster"].instance.setPixmapFromFile(ptr)

		if self.viewParams["elements"]["backdrop"]["visible"] and not self.usedStillPicture:
			if self.resetBackdrop:
				self.resetBackdropImage()

	def onPosterLoaded(self, target, error):
		# the selection may have moved on meanwhile
		if error is None and target == self.whatPoster:
			self.showPoster(forceShow=True)

	def onBackdropLoaded(self, target, error):
		if error is None and target == self.whatBackdrop:
			self.showBackdrop(forceShow=True)

	def downloadPicture(self, key, width, height, target, onLoaded):
		details = self.details

		def onDone(name, error):
			# without the cache all titles have the same file name
			if self.usePicCache or details is self.details:
				onLoaded(name, error)

		if details.get(key):
			url = details[key].replace("&width=999&height=999", f"&width={width}&height={height}")
			printl(f"download url: {url}", self, "D")
			# an unknown server has no token
			downloadToFile(url, target, self.plexInstance.get_hTokenForServer(details["server"]), onDone, self)
		else:
			printl(f"no {key} available", self, "D")

	def finishLayout(self):
		"""
		adds buttons pics from xml and handles fastScrollMode function
		"""

		# we use this for override playback mode if wanted
		self.initPlaybackMode()

		self.initColorFunctions()

		if self.miniTv:
			self.initMiniTv(self.viewParams["settings"]["backdropVideoWidth"], self.viewParams["settings"]["backdropVideoHeight"])

		# we do like we pressed the button to init the right names
		if DP_View.firstFunctionLevel == "2":
			self.onKey2()
		else:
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

	def getSeenVisus(self):
		self.seenPic = loadPicture(str(self.guiElements["seenPic"]))
		printl(f"self.seenPic: {self.seenPic}", self, "D")

		self.startedPic = loadPicture(str(self.guiElements["startedPic"]))
		printl(f"self.startedPic: {self.startedPic}", self, "D")

		self.unseenPic = loadPicture(str(self.guiElements["unseenPic"]))
		printl(f"self.unseenPic: {self.unseenPic}", self, "D")

	def processGuiElements(self):
		# this is always the case when the view starts the first time

		for element in self.viewParams["elements"]:
			printl(f"element:{element}", self, "D")
			visibility = self.viewParams["elements"][element]["visible"]

			self.alterGuiElementVisibility(element, visibility)

	def processSubViewElements(self, myType):
		"""A special subView has its own params, else those of the main view count."""
		subViewParams = self.viewParams.get("subViews", {}).get(myType, {})
		# the list is also set again for a changed mark: what counts is how it was before this level
		storage = self.viewChangeStorage.setdefault(self.viewStep, {})

		for element, params in subViewParams.items():
			before = storage.setdefault(element, {})
			if "visible" in params:
				before.setdefault("visible", bool(self[element].getVisible()))
				self.alterGuiElementVisibility(element, params["visible"])

			if "xCoord" in params and "yCoord" in params:
				if "xCoord" not in before:
					before["xCoord"], before["yCoord"] = self[element].getPosition()
				self.alterGuiElementPosition(element, int(params["xCoord"]), int(params["yCoord"]))

	def restoreElementsInViewStep(self):
		"""
		restores gui elements according to the self.viewChangeStorage dict and self.viewStep
		"""
		printl(f"viewChangeStorage:{self.viewChangeStorage}", self, "D")

		# +1 is the correction for viewStep
		key = self.viewStep + 1

		# key 0 is when we leave the view there will never be data to change ;-)
		if key != 0:
			for element, params in self.viewChangeStorage.pop(key, {}).items():
				if "visible" in params:
					self.alterGuiElementVisibility(element, params["visible"])

				if "xCoord" in params:
					self.alterGuiElementPosition(element, params["xCoord"], params["yCoord"])

	def alterGuiElementVisibility(self, element, visibility):
		names = [element, f"{element}Label"]
		if element.startswith("btn_"):
			names.append(f"{element}Text")

		for name in names:
			if name in self:
				if visibility:
					self[name].show()
				else:
					self[name].hide()

	def alterGuiElementPosition(self, element, xCoord, yCoord):
		xElement, yElement = self[element].getPosition()

		label = f"{element}Label"
		if label in self and self[label].skinAttributes is not None:  # it moves along
			xLabel, yLabel = self[label].getPosition()
			self[label].setPosition(xCoord + xLabel - xElement, yCoord + yLabel - yElement)

		self[element].setPosition(xCoord, yCoord)

	def resetGuiElementsInFastScrollMode(self):
		# lets hide them so that fastScroll does not show up old information
		self.hideMediaPixmaps()

		if not self.usedStillPicture:
			self.resetBackdropImage()

	def resetBackdropImage(self):
		ptr = f"{defaultSkinsFolderPath}/default/images/picreset.png"
		self["backdrop"].instance.setPixmapFromFile(ptr)

	def handleRatedPixmaps(self):
		# german ratings come as "de/12", "DE/FSK 12" or just "12"
		rating = self.details.get("contentRating", "").upper().replace("DE/", "").replace("FSK", "").strip(" -")
		self.showPixmapNum("rated", self.RATED_PIXMAPS.get(rating), rating)

	def handleSoundPixmaps(self):
		media = self.getMedia()
		audio = media.get("audioCodec", "").upper()
		if audio == "DCA" and media.get("audioProfile", "").lower() in ("ma", "hra"):
			audio = "DCA-MA"
		self.showPixmapNum("sound", self.SOUND_PIXMAPS.get(audio), audio)

	def handleSoundChannelsPixmaps(self):
		channels = self.getMedia().get("audioChannels", "")
		self.showPixmapNum("soundchannels", self.CHANNELS_PIXMAPS.get(channels), channels)

	def handleResolutionPixmaps(self):
		resolution = self.getMedia().get("videoResolution", "").upper()
		self.showPixmapNum("resolution", self.RESOLUTION_PIXMAPS.get(resolution), resolution)

	def handleAspectPixmaps(self):
		aspect = self.getMedia().get("aspectRatio", "")
		try:  # the server rounds to 1.33, 1.66, 1.78, 1.85, 2.20 and 2.35
			ratio = float(aspect)
			index = next(y for x, y in self.ASPECT_PIXMAPS if ratio < x)
		except ValueError:
			index = None
		self.showPixmapNum("aspect", index, aspect)

	def handleCodecPixmaps(self):
		# we take always the first entry. later we have to chech which one is selected
		codec = self.getMedia().get("videoCodec", "").upper()
		self.showPixmapNum("codec", self.CODEC_PIXMAPS.get(codec), codec)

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

	def handlePopularityPixmaps(self):
		# rating is 0-10; the ProgressBar range is 0-100. Multiply before the
		# int() so e.g. 5.5 shows 2.75 stars instead of being truncated to 5.0.
		popularity = getRatingValue(self.details)
		self["rating_stars"].setValue(int(popularity * 10))
		self["rating_stars"].show()

	def getPictureInformationToLoad(self):
		# if pic cache is not configured we set a name that will not exist to force download each time from server
		if not self.usePicCache:
			self.pname = "temp"
			self.bname = "temp"
			self.mediaPath = config.plugins.dreamplex.logfolderpath.value

		self.whatPoster = f"{self.mediaPath}{self.image_prefix}_{self.pname}{self.poster_postfix}"
		self.whatBackdrop = f"{self.mediaPath}{self.image_prefix}_{self.bname}{self.backdrop_postfix}"

		# FIX Wrong backdrop
		if self.currentViewType.endswith("Backdrop") and self.currentViewMode == "ShowEpisodesDirect" and self.bname != self.pname:
			alterBackdrop = f"{self.mediaPath}{self.image_prefix}_{self.pname}{self.backdrop_postfix}"
			if not exists(self.whatBackdrop) and exists(alterBackdrop):
				self.whatBackdrop = alterBackdrop
				self.resetBackdrop = True
				self.changeBackdrop = True

		printl(f"self.whatPoster : {self.whatPoster}", self, "D")
		printl(f"self.whatBackdrop: {self.whatBackdrop}", self, "D")

	def filter(self):
		if self.onNumberKeyLastChar == " ":
			self["listview"].setList(self.beforeFilterListViewList)

			# we also have to reset the variable because this one is passed to player
			self.listViewList = self.beforeFilterListViewList
			# a new list starts at the top: the receiver's listbox keeps the old
			# index, cut down to the new length, which landed on an arbitrary row -
			# the last one, once RED had left the cursor deep in the whole list
			self["listview"].setIndex(0)
		else:
			# [:1], not [0]: an empty title would raise. The letter is a capital
			matching = [x for x in self.beforeFilterListViewList if x[1].get("title", "")[:1].upper() == self.onNumberKeyLastChar]

			# a letter no title starts with used to leave an empty list and "no
			# data retrieved" on screen; keep the list that was there instead
			if matching:
				self.listViewList = matching
				self["listview"].setList(self.listViewList)
				self["listview"].setIndex(0)

		self.refresh()

	def closePlugin(self):
		if config.plugins.dreamplex.useBackdropVideos.value and self.loadedStillPictureLib:
			self.stopBackdropVideo()

		super().closePlugin()

	def restoreLiveTv(self):
		printl("restoring liveTv", self, "D")
		self.session.nav.playService(getLiveTv())

	def stopBackdropVideo(self):
		# stop the m1v playback to avoid blocking the playback of the movie
		self["stillPicture"].finishStillPicture()
