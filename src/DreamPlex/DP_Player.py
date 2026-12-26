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

from os import remove
from shutil import copy2
from time import localtime, time, strftime

from Screens import Standby  # inStandby changes, so the module
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.MinuteInput import MinuteInput
from Screens.ChoiceBox import ChoiceBox
from Screens.HelpMenu import HelpableScreen
from Tools.ISO639 import LanguageCodes

from enigma import eServiceReference, iPlayableService, eTimer, iServiceInformation, ePicLoad, eDVBVolumecontrol

from Tools import Notifications
from Tools.Directories import fileExists

from Components.VolumeControl import VolumeControl
from Components.AVSwitch import AVSwitch
from Components.config import config
from Components.Pixmap import Pixmap
from Components.Label import Label
from Components.ActionMap import ActionMap
from Components.Slider import Slider
from Components.Sources.StaticText import StaticText
from Components.Language import language
from Components.ServiceEventTracker import ServiceEventTracker, InfoBarBase

from Screens.AudioSelection import AudioSelection
from Screens.InfoBarGenerics import InfoBarShowHide, \
	InfoBarSeek, InfoBarAudioSelection, \
	InfoBarServiceNotifications, InfoBarSimpleEventView, \
	InfoBarExtensions, InfoBarNotifications, \
	InfoBarSubtitleSupport, InfoBarServiceErrorPopupSupport, InfoBarCueSheetSupport, InfoBarMoviePlayerSummary

from .DPH_Singleton import Singleton
from .DP_Display import DPS_DisplayPlayer, displayLayout
from .DP_PlayerExtras import PlayerExtras
from .DP_Players import players
from .DPH_ScreenHelper import DPH_ScreenHelper

from .__common__ import printl2 as printl, buildMediaChoiceName, runInThread, fireAndForget, sessionReports, PlaybackClock, isMissingVideoSinkError, downloadToFile
from . import _  # _ is translation


# how often playback progress is reported to the server. It used to be
# repeated in four places that could disagree; keep it in one.
TIMELINE_INTERVAL_MS = 5000

# a service names its tracks only after it has started, the subtitles of some
# files not before the first one is due
SUBTITLE_INTERVAL_MS = 3000
SUBTITLE_START_MS = 500
SUBTITLE_ATTEMPTS = 40
AUDIO_INTERVAL_MS = 1000
AUDIO_ATTEMPTS = 20

# an "end of file" before this part of the title is a broken connection
END_OF_TITLE = 0.85


class InfobarAudioSelectionExtended(InfoBarAudioSelection):
	def __init__(self):
		InfoBarAudioSelection.__init__(self)

	def audioSelection(self):
		printl("mh: audioSelection", self, "D")
		# our own callback: the image's audioSelected() is gone since OpenATV 7.6
		self.session.openWithCallback(self.audioSelectionClosed, myAudioSelection, infobar=self)

	def audioSelectionClosed(self, result=None):
		printl(f"result: {result}", self, "D")


class myAudioSelection(AudioSelection):
	def __init__(self, session, infobar=None):
		printl(f"mh: myAudioSelection.__init__: session={session}, infobar={infobar}", self, "D")

		AudioSelection.__init__(self, session, infobar)
		self.skinName = ["AudioSelection"]


class DP_Player(Screen, InfoBarBase, InfoBarShowHide, InfoBarCueSheetSupport,
		InfoBarSeek, InfobarAudioSelectionExtended, HelpableScreen,
		InfoBarServiceNotifications, InfoBarSimpleEventView,
		InfoBarSubtitleSupport, InfoBarServiceErrorPopupSupport, InfoBarExtensions, InfoBarNotifications, DPH_ScreenHelper, PlayerExtras):

	ALLOW_SUSPEND = True  # OpenViX: else the power key does nothing in here
	ENIGMA_SERVICE_ID = None
	ENIGMA_SERVICETS_ID = 0x1		#1
	ENIGMA_SERVIDEM2_ID = 0x3		#3
	ENIGMA_SERVICEGS_ID = 0x1001  # 4097

	seek = None
	resume = False
	resumeStamp = 0
	server = None
	media_id = None
	id = None
	url = None
	transcodingSession = None
	universalTranscoder = False
	transcoderHeartbeat = None
	videoData = None

	selection = None
	audioWatcher = None
	audioAttempts = 0
	isOver = False  # the player only waits for the chance to close
	loading = None  # one object for each title that is asked for, None while one plays
	tempPoster = None
	ptr = None  # the cover
	playbackType = None
	playSessionID = None
	reportsPlayback = None
	reportedPaused = False
	playbackClock = None
	timelineWatcher = None
	seekwatcherThread = None
	missingVideoSinkNotified = False
	whatPoster = None
	subtitleWatcher = None
	mhSeekHack = 0  # attempts to resume that came too early

	def __init__(self, session, listViewList, currentIndex, libraryName, autoPlayMode, resumeMode, playbackMode, forceResume=False, isExtraData=False, sessionData=None, subtitleData=None, startedByRemotePlayer=False, wantedPlayer=None):
		Screen.__init__(self, session)

		if libraryName == "music":
			self.skinName = "DPS_MusicPlayer"
			self.calculateEndingTime = False
		else:
			self.skinName = "DPS_VideoPlayer"
			self.calculateEndingTime = True

		for x in HelpableScreen, InfoBarShowHide, InfoBarBase, InfoBarSeek, \
				InfobarAudioSelectionExtended, InfoBarSimpleEventView, \
				InfoBarServiceNotifications, InfoBarSubtitleSupport, \
				InfoBarServiceErrorPopupSupport, InfoBarExtensions, InfoBarNotifications:
			printl(f"x: {x}", self, "D")
			x.__init__(self)

		# InfoBarSeek tells us every seek state it settles on: that, and not
		# the pause key, is what the clock and the pause reports follow
		self.onPlayStateChanged.append(self.onSeekStateChanged)
		printl(f"currentIndex: {currentIndex}", self, "D")

		self.listViewList = listViewList
		self.currentIndex = currentIndex
		self.listCount = len(self.listViewList) - 1  # list starts counting with 0
		self.playerData = {}
		self.autoPlayMode = autoPlayMode
		self.resumeMode = resumeMode
		self.forceResume = forceResume  # we use this to able to resume out of android or ios
		self.playbackMode = playbackMode
		self.wantedPlayer = wantedPlayer  # only for what is played now, else the one of the settings
		self.isExtraData = isExtraData
		self.sessionData = sessionData
		self.subtitleData = subtitleData
		self.startedByRemotePlayer = startedByRemotePlayer
		self.onChangedEntry = []

		printl(f"mh: subtitleData={subtitleData}", self, "D")

		# we add this for vix images due to their long press button support
		self.LongButtonPressed = False

		self.libraryName = libraryName

		self.plexInstance = Singleton().getPlexInstance()

		self.initScreen(self.skinName)

		self.bufferslider = Slider(0, 100)
		self["bufferslider"] = self.bufferslider

		self.bufferPercent = 0

		self["actions"] = ActionMap(["DPS_Player"],
		{
		"cancel": self.hide,
		"exitFunction": self.exitFunction,
		"keyTv": self.leavePlayer,
		"stop": self.leavePlayer,
		"seekManual": self.seekManual,
		"playNext": self.playNextEntry,
		"playPrevious": self.playPreviousEntry,
		"chapters": self.showChapters,
		"chapterNext": self.nextChapter,
		"chapterPrevious": self.previousChapter,
		}, -2)

		self["poster"] = Pixmap()
		self["shortDescription"] = Label()
		self["mediaTitle"] = StaticText()
		self["endingTime"] = Label()

		self.volumeHandler = eDVBVolumecontrol.getInstance()
		self.volumeControlInstance = VolumeControl.instance

		self.EXpicloadPoster = ePicLoad()

		# it will stop up/down/movielist buttons opening standard movielist whilst playing movie in plex
		if "MovieListActions" in self:
			self["MovieListActions"].setEnabled(False)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap={
			iPlayableService.evUser + 10: self.__evAudioDecodeError,
			iPlayableService.evUser + 11: self.__evVideoDecodeError,
			iPlayableService.evUser + 12: self.__evPluginError,
			iPlayableService.evBuffering: self.__evUpdatedBufferInfo,
			iPlayableService.evEOF: self.__evEOF,
			iPlayableService.evUpdatedInfo: self.__evUpdatedInfo,
		})

		self.resume = False

		config.misc.standbyCounter.addNotifier(self.onStandby, initial_call=False)
		self.onShown.append(self.leaveAfterStandby)  # a close() in onExecBegin waits for the next time, which never comes
		self.onClose.append(self.onPlayerClosed)
		self.initExtras()

		if not sessionData:
			if self.isExtraData:
				self.media_id = isExtraData[0]  # "125629"
				mediaFileUrl = isExtraData[1]  # "http://92.60.8.106:34400/services/iva/assets/853333/video.mp4?bitrate=1500"
				self.buildPlayerData(mediaFileUrl, isExtraData=True)
			else:
				# from here we go on
				self.onFirstExecBegin.append(self.playMedia)
		else:
			service1 = self.session.nav.getCurrentService()
			self.seek = service1 and service1.seek()
			self.setSeekState(self.SEEK_STATE_PLAY)

			self.onLayoutFinish.append(self.resumePlayerData)

	def __evUpdatedInfo(self):
		if self.resume and self.resumeStamp is not None and self.resumeStamp > 0.0:
			# evUpdatedInfo fires again and again while a resume is pending,
			# and this used to build a NEW eTimer every time. Replacing a live
			# one drops the last Python reference to a timer whose callback
			# may be on the stack - enigma2 dispatches service events
			# synchronously from C++ - which is the shape of a use-after-free.
			# Keep the one object for the life of the player and just (re)arm
			# it: the next entry of a playlist needs it again. (Spotted by
			# DreamFin while chasing a native crash.)
			if self.seekwatcherThread is None:
				self.seekwatcherThread = eTimer()
				self.seekwatcherThread.callback.append(self.seekWatcher)
				self.mhSeekHack = 0

			self.seekwatcherThread.start(900, False)
			return

	def resumePlayerData(self):
		self.playerData = self.sessionData[0]

		self.ptr = self.sessionData[1]

		# the title went on while the library was open, so its clock does too
		clock = self.playerData[self.currentIndex].pop("playbackClock", None)

		self.renderPoster()

		self.setPlayerData()

		self.startTimelineWatcher(clock)
		self.startExtras()

	def createSummary(self):
		return DPS_DisplayPlayer if displayLayout.isWanted() else InfoBarMoviePlayerSummary

	def getVolume(self):
		return self.volumeHandler.getVolume()

	def setVolume(self, volume):
		# set new volume
		self.volumeHandler.setVolume(volume, volume)
		if self.volumeControlInstance is not None:
			self.volumeControlInstance.volumeDialog.setValue(volume)  # update progressbar value
			self.volumeControlInstance.volumeDialog.show()
			self.volumeControlInstance.hideVolTimer.start(3000, True)

	def playMedia(self):
		selection = self.listViewList[self.currentIndex]
		printl(f"selection: {selection}", self, "D")

		if "parentRatingKey" in selection[1]:  # this is the case with shows
			self.show_id = selection[1]['parentRatingKey']
			self.isShow = True
		else:
			self.isShow = False

		self.media_id = selection[1]['ratingKey']
		self.selection = selection
		mediaId = self.media_id
		server = selection[1]['server']
		self.loading = loading = object()

		self.setPoster()

		# resolving the media options and building the player data are two
		# network round trips; hint that we are working until setPlayerData
		# replaces this with the real title
		try:
			self["mediaTitle"].setText(_("Loading..."))
		except Exception:
			pass

		# asking the server for the media options is a network round trip:
		# keep it off the enigma2 main loop so the GUI cannot freeze
		def work():
			plex = Singleton().getPlexInstance()
			# the playback type first: getMediaOptionsToPlay() already reads it
			# (getTranscodeSettings() only builds the client capabilities when
			# it says "transcode"), so setting it later, in setSelectedMedia(),
			# left that read on the previous type - with a server configured as
			# streamed, the first transcoded play sent its capabilities empty
			plex.setPlaybackType(str(self.playbackMode))
			return plex.getMediaOptionsToPlay(mediaId, server, False, myType=selection[1]['tagType'])

		def onDone(mediaOptions, error):
			# with NEXT pressed twice the first answer is about a title nobody waits for
			if self.loading is loading:
				self.onMediaOptionsReady(mediaOptions, error)

		runInThread(work, onDone, screen=self)

	def onMediaOptionsReady(self, mediaOptions, error):
		if error is not None or not mediaOptions:
			printl(f"could not get media options: {error}", self, "E")
			self.session.openWithCallback(self.leaveAfterError, MessageBox, (_("Error:") + "\n%s") % (error or Singleton().getPlexInstance().getLastErrorMessage()), MessageBox.TYPE_INFO)

			return

		self.count, self.options, self.server = mediaOptions

		self.selectMedia(self.count, self.options, self.server)

	def leaveAfterError(self, *answer):
		"""Nothing plays, so an empty player is of no use."""
		self.session.nav.stopService()
		self.close((False, ))

	def selectMedia(self, count, options, server):
		# if we have two or more files for the same movie, then present a screen
		self.options = options
		self.server = server

		if not self.options:
			response = Singleton().getPlexInstance().getLastResponse()
			self.session.openWithCallback(self.leaveAfterError, MessageBox, (_("Error:") + "\n%s") % response, MessageBox.TYPE_INFO)
		else:
			if count > 1:
				printl("we have more than one playable part ...", self, "I")
				indexCount = 0
				functionList = []

				for items in self.options:
					printl(f"item: {items}", self, "D")
					name = buildMediaChoiceName(items)

					printl(f"name {name}", self, "D")
					functionList.append((name, indexCount, ))
					indexCount += 1

				self.session.openWithCallback(self.setSelectedMedia, ChoiceBox, title=_("Select media to play"), list=functionList)

			else:
				# only one version: play it directly with an explicit choice,
				# so a None choice can only mean "dialog cancelled"
				self.setSelectedMedia((None, 0))

	def setSelectedMedia(self, choice=None):
		printl(f"choice: {choice}", self, "D")

		if choice is None:
			# the version dialog was cancelled (EXIT) -> go back, do not play
			printl("selection cancelled, leaving player", self, "I")
			self.close((False, ))
			return

		result = int(choice[1])

		printl(f"result: {result}", self, "D")

		# remember which VERSION was picked so the transcoder serves it too
		selectedOption = self.options[result]
		if len(selectedOption) > 7 and selectedOption[7] is not None:
			Singleton().getPlexInstance().setSelectedVersion(selectedOption[7])

		# the playback type was set before asking for the options (playMedia)
		mediaFileUrl = Singleton().getPlexInstance().mediaType({'key': self.options[result][0], 'file': self.options[result][1]}, self.server)
		printl(f"We have selected media at {mediaFileUrl}", self, "I")

		self.buildPlayerData(mediaFileUrl)

	def buildPlayerData(self, mediaFileUrl, isExtraData=False):
		# playLibraryMedia talks to the server (and starting a transcode
		# session can take seconds): off the main loop it goes
		mediaId, loading = self.media_id, self.loading

		def work():
			Singleton().getPlexInstance().setWantedPlayer(self.wantedPlayer)
			return Singleton().getPlexInstance().playLibraryMedia(mediaId, mediaFileUrl, isExtraData=isExtraData)

		def onDone(playerData, error):
			if self.loading is loading:  # see playMedia()
				self.onPlayerDataReady(playerData, error)

		runInThread(work, onDone, screen=self)

	def onPlayerDataReady(self, playerData, error):
		if error is not None or not playerData:
			printl(f"could not build player data: {error}", self, "E")
			self.session.openWithCallback(self.leaveAfterError, MessageBox, (_("Error:") + "\n%s") % (error or Singleton().getPlexInstance().getLastErrorMessage()), MessageBox.TYPE_INFO)

			return

		self.playerData[self.currentIndex] = playerData

		# populate addional data
		self.setPlayerData()

		self.playSelectedMedia()

	def playSelectedMedia(self):
		if self.isExtraData:
			self.play()
		else:
			resumeStamp = self.playerData[self.currentIndex]['resumeStamp']
			printl(f"resumeStamp: {resumeStamp}", self, "I")

			if self.playerData[self.currentIndex]['fallback']:
				message = _("Sorry I didn't find the file on the provided locations")
				locations = _("Location:") + "\n " + self.playerData[self.currentIndex]['locations']
				suggestion = _("Please verify your direct local settings")
				fallback = _("I will now try to play the file via transcode.")

				self.session.openWithCallback(lambda *x: self.checkResume(resumeStamp), MessageBox, _("Warning:") + f"\n{message}\n\n{locations}\n\n{suggestion}\n\n{fallback}", MessageBox.TYPE_ERROR)
			else:
				self.checkResume(resumeStamp)

	def checkResume(self, resumeStamp):
		if resumeStamp > 0 and self.resumeMode:
			self.session.openWithCallback(self.handleResume, MessageBox, _(" This file was partially played.\n\n Do you want to resume?"), MessageBox.TYPE_YESNO)
		elif self.forceResume:
			self.play(resume=True)

		else:
			self.play()

	def handleResume(self, confirm):
		if confirm:
			self.play(resume=True)

		else:
			self.play()

	def setPoster(self):
		"""
		set params for poster via ePicLoad object
		"""

		self.whatPoster = None  # each title has its own
		instance = self["poster"].instance
		if instance is not None:  # a skin may do without
			self.EXscale = (AVSwitch().getFramebufferScale())
			self.EXpicloadPoster.setPara([instance.size().width(), instance.size().height(), self.EXscale[0], self.EXscale[1], 0, 1, "#002C2C39"])

		self.buildPosterData()

	def showPoster(self):
		if self["poster"].skinAttributes is not None:
			self.EXpicloadPoster.startDecode(self.whatPoster, 0, 0, False)
			self.ptr = self.EXpicloadPoster.getData()
			self.renderPoster()

		if config.plugins.dreamplex.lcd4linux.value:
			self.preparePosterForExternalUsage()

	def onPosterLoaded(self, target, error):
		# the next title may be running already
		if error is None and target == self.whatPoster:
			self.showPoster()

	def renderPoster(self):
		instance = self["poster"].instance
		if instance is not None and self.ptr is not None:
			instance.setPixmap(self.ptr)
			self["poster"].show()

	def setServiceReferenceData(self):
		self.setEnigmaServiceId()

		self.sref = eServiceReference(self.ENIGMA_SERVICE_ID, 0, self.url + self.playbackData.get("options", ""))
		self.sref.setName(self.getServiceTitle())

	def getStreamServiceId(self):
		"""4097, or the player of ServiceApp that was chosen as long as that is installed"""
		return self.playbackData.get("serviceId") or players.getServiceId()

	def getServiceTitle(self):
		"""what the display of the receiver shows: an episode says little without its show"""
		data = self.selection[1] if self.selection else {}
		show = data.get("grandparentTitle", "")
		if data.get("type") == "episode" and show and show != self.title:
			try:
				number = f"S{int(data['parentIndex']):02d}E{int(data['index']):02d} "
			except (KeyError, ValueError):
				number = ""
			title = f"{show} - {number}{self.title}"
		else:
			title = self.title
		return title

	def setEnigmaServiceId(self):
		if self.url[:4] == "http":  # this means we are in streaming mode so we will use sref 4097
			self.ENIGMA_SERVICE_ID = self.getStreamServiceId()

		elif self.url[-3:] == ".ts" or self.url[-4:] == ".iso":  # seems like we have a real ts file ot a iso file so we will use sref 1
			self.ENIGMA_SERVICE_ID = self.ENIGMA_SERVICETS_ID

		elif self.url[-5:] == ".m2ts":
			self.ENIGMA_SERVICE_ID = self.ENIGMA_SERVIDEM2_ID

		else:  # if we have a real file but no ts but for eg mkv we will use sref 4097
			self.ENIGMA_SERVICE_ID = self.getStreamServiceId()

		printl(f"self.ENIGMA_SERVICE_ID = {self.ENIGMA_SERVICE_ID}", self, "I")

	def leaveTitle(self, EOF=False):
		"""This title is over, the next one is not there yet."""
		if self.loading is None:  # else it has been left already
			self.reportEnd(EOF)

			# they would go on with this title until the server has answered: the
			# countdown started the title after the next one, too
			self.stopWatchers()
			self.hideHint()
			self.endWinding()
			self.resume = False
			self.session.nav.stopService()

	def playNextEntry(self, EOF=False):
		if self.listViewList:  # an extra may come without a list
			self.leaveTitle(EOF)
			# after the last one we start all over
			self.currentIndex = self.currentIndex + 1 if self.currentIndex < self.listCount else 0
			printl(f"nextIndex: {self.currentIndex} of {self.listCount}", self, "D")
			self.playMedia()

	def playPreviousEntry(self):
		if self.listViewList:
			self.leaveTitle()
			# before the first one we start at the end. A list from another place may be shorter
			self.currentIndex = self.currentIndex - 1 if 0 < self.currentIndex <= self.listCount else self.listCount
			self.playMedia()

	def play(self, resume=False):
		if self.isOver:  # the receiver went into standby while a question was open
			return

		self.loading = None
		self.session.nav.stopService()

		self.setServiceReferenceData()

		# before the service starts: its first events already ask for it, and
		# found the answer that was given for the title before
		self.resume = resume
		self.mhSeekHack = 0

		self.session.nav.playService(self.sref)

		service1 = self.session.nav.getCurrentService()
		self.seek = service1 and service1.seek()

		self.startTimelineWatcher()
		self.startAudioWatcher()
		self.startExtras()

		sesd = self.plexInstance.getSelectedEmbeddedSubtitleData()
		if sesd is not None:
			self.subtitleData = sesd

		printl(f"mh: subtitleData={self.subtitleData}", self, "D")

		if self.subtitleData is None or self.subtitleData["id"] == -1:
			self.disableSubtitleNow()
			if self.subtitleData is None and self.playbackData.get("subtitlePosition") is not None and self.playbackType == "0" and self.ENIGMA_SERVICE_ID in players.PROGRAMS:
				self.startSubtitleTrack()
		elif self.playbackType != "1":  # not for a transcoded title: the server draws them into the picture
			self.startSubtitleWatcher()

		printl(f"mh: playbackType={self.playbackType}", self, "D")

		self["bufferslider"].setValue(100 if self.playbackType == "2" or self.ENIGMA_SERVICE_ID in players.PROGRAMS else 1)

	def startSubtitleTrack(self):
		"""The track chosen at the server, its place in the file is that in the list of ServiceApp."""
		self.subtitleAttempts = SUBTITLE_ATTEMPTS
		self.subtitleWatcher = eTimer()
		self.subtitleWatcher.callback.append(self.showSubtitleTrack)
		self.subtitleWatcher.start(SUBTITLE_START_MS, False)

	def showSubtitleTrack(self):
		self.subtitleAttempts -= 1
		subtitles = self.getServiceInterface("subtitle")
		tracks = subtitles.getSubtitleList() if subtitles else []
		track = next((x for x in tracks or [] if x[0] == 2 and x[1] == self.playbackData["subtitlePosition"]), None)
		if track is not None:
			self.enableSubtitleNow(track)
		if track is not None or self.subtitleAttempts <= 0:
			self.subtitleWatcher.stop()
			self.subtitleWatcher = None  # the next title may need the other one

	def startSubtitleWatcher(self):
		if self.subtitleWatcher is None:
			self.subtitleWatcher = eTimer()
			self.subtitleWatcher.callback.append(self.subtitleChecker)
		self.subtitleWatcher.start(SUBTITLE_INTERVAL_MS, False)

	# parts from AudioSelction.py from fillList()
	def subtitleChecker(self):
		try:
			subtitles = self.getCurrentServiceSubtitle()
			subtitlelist = subtitles.getSubtitleList()

			printl(f"what: {subtitlelist}", self, "D")

			foundDefined = False

			if len(subtitlelist):
				for x in subtitlelist:

					description = "?"
					myLanguage = _("<unknown>")
					# the label above is translated, so it cannot also serve as the
					# sentinel further down: in Spanish it reads "<desconocido>" and
					# any comparison against "<unknown>" silently stops matching.
					languageIsUnknown = True

					if x[4] != "und":
						foundDefined = True  # mh
						languageIsUnknown = False

						if x[4] in LanguageCodes:
							myLanguage = LanguageCodes[x[4]][0]
						else:
							myLanguage = x[4]

					if x[0] == 0:
						description = "DVB"

					elif x[0] == 1:
						description = "TTX"

					elif x[0] == 2:
						# newer images know more kinds: one of those must not end the search
						types = ("?", "UTF-8 text", "SSA", "ASS", ".SRT file", "VOB", "PGS")
						description = types[x[2]] if x[2] < len(types) else "?"

					printl(f"mh: myLanguage={myLanguage} description={description}", self, "D")

					myLanguageFromPlex = self.subtitleData["languageCode"]

					try:
						if myLanguageFromPlex in LanguageCodes:
							myLanguageFromPlex = LanguageCodes[myLanguageFromPlex][0]

						printl(f"myLanguage: {myLanguage} / myLanguageFromPlex: {myLanguageFromPlex}", self, "D")

						#mh : external force subs are first in list and are undefined
						forceMatch = False
						if self.plexInstance.getServerConfig().useForcedSubtitles.value:
							if not foundDefined:
								if languageIsUnknown:
									if description == "UTF-8 text":
										try:
											if self.playerData[self.currentIndex]['usingExtForcedSubs'] is True:
												forceMatch = True
												printl("mh: force match", self, "D")

										except Exception as e:
											printl(f"Subtitle Message (3): {e}", self, "D")

						if myLanguageFromPlex == myLanguage or forceMatch:  # check force match
							printl("we have a match ...", self, "D")

							self.disableSubtitleNow()  # else they are on in the menu but not in the picture until toggled
							self.enableSubtitleNow(x)
							self.subtitleWatcher.stop()
							break

					except Exception as e:
						printl(f"Subtitle Message (2): {e}", self, "D")

		except Exception as e:
			printl(f"Subtitle Message: {e}", self, "D")

	def enableSubtitleNow(self, subtitles):
		try:
			self.enableSubtitle(subtitles)
		except Exception as e:
			printl(f"Subtitle Message: {e}", self, "W")

	def disableSubtitleNow(self):
		self.enableSubtitleNow(None)

	def startTimelineWatcher(self, clock=None):
		self.timelineWatcher = eTimer()
		self.timelineWatcher.callback.append(self.updateTimeline)

		# our own clock, because in transcoded HLS the decoder never has a
		# position to offer. Starts at the resume point so the very first
		# report already lands where playback actually is, not at zero
		if clock is not None:
			self.playbackClock = clock
		else:
			self.playbackClock = PlaybackClock()
			# a title played from the start although it has a resume point
			# starts at zero: a stream without a position of its own was
			# reported ahead by the resume point and started too late next time
			try:
				startAt = int(self.resumeStamp) if self.resume and self.resumeStamp else 0
			except (TypeError, ValueError):
				startAt = 0
			self.playbackClock.start(startAt)

		# the timer only fires after its interval, so the server would not
		# hear about this playback for another interval: report at once
		self.updateTimeline()

		# and start it right here. It used to be started from four other
		# places instead, and none of them won for streamed/transcoded
		# playback: resumePlayerData() started a timer that play() then
		# threw away by calling this method again (play() only started it
		# again for direct local), and the bufferFull event that would
		# have covered it never arrives on HLS. The result on hardware was
		# zero updateTimeline() calls for a whole playback - no progress
		# reported and the PlaybackClock left inert.
		self.timelineWatcher.start(TIMELINE_INTERVAL_MS, False)

	def pauseService(self):
		if self.playbackType == "1" and self.universalTranscoder:
			self.transcoderHeartbeat = eTimer()
			self.transcoderHeartbeat.callback.append(self.keepTranscoderAlive)
			self.transcoderHeartbeat.start(10000, False)

		# the last word of the decoder before the pause. While it lasts the
		# clock is all there is, see getPlaybackPosition(), and it has not
		# heard from the decoder since the last report, up to five seconds
		# ago - much longer ago in playback time after winding
		self.getPlaybackPosition()

		# the report timer is NOT stopped: a paused playback goes on being
		# reported, as paused, for as long as the pause lasts. The clock and
		# the report of the pause itself follow the seek state this ends in,
		# see onSeekStateChanged()
		super(DP_Player, self).pauseService()

	def onSeekStateChanged(self, state):
		"""Follow the pause: stop and restart our clock, and tell the server.

		enigma2 calls this with every seek state it settles on. The clock and
		the reports used to hang on pauseService()/unPauseService() instead:

		- unPauseService() is not the only way out of a pause. With "last
				speed" picked for the pause key in the image's seek settings that
				key ends the pause through setSeekState(), and nothing restarted
				the report timer or the clock (read in InfoBarGenerics of OpenATV
				6.4, 7.6 and 8.0);
		- a pause that enigma2 turns down (a service that cannot pause) was
				taken for one: the clock and the timer stopped with the video
				still running;
		- the pause was reported once and then nothing, for as long as it
				lasted.

		The seek state covers the three. It is read from self.seekstate, as
		updateTimeline() reads it: while winding by jumps the state handed
		over is a made-up one.
		"""
		paused = (self.seekstate == self.SEEK_STATE_PAUSE)

		if self.playbackClock is not None:
			if paused:
				self.playbackClock.pause()
			else:
				self.playbackClock.resume()

		if paused != self.reportedPaused:
			self.reportedPaused = paused

			if self.timelineWatcher is not None:
				# now, not at the next tick up to five seconds away ...
				self.updateTimeline()

				# ... and the next one a whole interval after this. Started
				# rather than left alone: bufferEmpty() stops this timer too,
				# and the end of a pause has always set it going again
				self.timelineWatcher.start(TIMELINE_INTERVAL_MS, False)

	def unPauseService(self):
		# the one of the image also ends winding by jumps, which left the sound
		# off for good, and takes the pause off the display
		super(DP_Player, self).unPauseService()
		self.skipToggleShow = False  # it hides nothing here that OK would have to skip
		self.hide()

		if self.transcoderHeartbeat is not None:
			self.transcoderHeartbeat.stop()

		# clock and report: onSeekStateChanged(), called by setSeekState()

	def endWinding(self):
		"""Winding by jumps turns the sound off until it ends."""
		if self.seekAction:
			self.seekAction = 0
			self.LastseekAction = False
			self.doPause(False)

	def getTitle(self):
		# applySkin asks for the title while the version-selection dialog is
		# still open, i.e. before playerData is filled - never crash here
		try:
			return str(self.playerData[self.currentIndex]['videoData']['title'])
		except (KeyError, TypeError, IndexError):
			return ""

	def setPlayerData(self):
		self.playbackData = self.playerData[self.currentIndex]
		self.videoData = self.playerData[self.currentIndex]['videoData']

		self.resumeStamp = int(self.playbackData['resumeStamp']) / 1000  # plex stores seconds * 1000
		self.server = str(self.playbackData['server'])
		self.id = str(self.playbackData['id'])
		self.playSessionID = self.playbackData.get('playSessionID')

		# what the queue of reports (sessionReports) tells one playback from
		# another by. Ours, and new with every title: the server's session id
		# will not do, an extra started after a title carries the id of that
		# title (playLibraryMedia() only mints one when there is none), and
		# the reports of a playback already closed are refused
		self.reportsPlayback = object()
		self.url = str(self.playbackData['playUrl'])
		self.transcodingSession = str(self.playbackData['transcodingSession'])
		self.playbackType = str(self.playbackData['playbackType'])
		self.universalTranscoder = self.playbackData['universalTranscoder']

		self.title = self.videoData['title']
		self["mediaTitle"].setText(self.title)

		self.shortDescription = self.videoData['summary']
		self["shortDescription"].setText(self.shortDescription)

	def __evUpdatedBufferInfo(self):
		if self.playbackType == "2":
			self.bufferFull()
		else:
			self.bufferInfo()

	def toggleShow(self):
		if self.playbackType != "2":
			self.bufferInfo()

		super(DP_Player, self).toggleShow()

	def bufferInfo(self):
		if self.ENIGMA_SERVICE_ID in players.PROGRAMS:
			return  # they often do not know it, and enigma2 then crashes: a tuple with nothing in it, which no "except" catches
		try:
			bufferInfo = self.session.nav.getCurrentService().streamed().getBufferCharge()

			self.bufferPercent = bufferInfo[0]

			if int(self.bufferPercent) > 10:
				self["bufferslider"].setValue(int(self.bufferPercent))
			else:
				self["bufferslider"].setValue(1)

			if self.bufferPercent > 95:
				self.bufferFull()

			if self.bufferPercent == 0 and (bufferInfo[1] != 0 and bufferInfo[2] != 0):
				self.bufferEmpty()
		except Exception:
			pass

	def __evAudioDecodeError(self):
		try:
			currPlay = self.session.nav.getCurrentService()
			sTagAudioCodec = currPlay.info().getInfoString(iServiceInformation.sTagAudioCodec)
			printl(f"audio-codec {sTagAudioCodec} can't be decoded by hardware", self, "I")
			Notifications.AddNotification(MessageBox, _("This Box can't decode %s streams!") % sTagAudioCodec, type=MessageBox.TYPE_INFO, timeout=10)

		except Exception as e:
			printl(f"exception: {e}", self, "W")

	def __evVideoDecodeError(self):
		try:
			currPlay = self.session.nav.getCurrentService()
			sTagVideoCodec = currPlay.info().getInfoString(iServiceInformation.sTagVideoCodec)
			printl(f"video-codec {sTagVideoCodec} can't be decoded by hardware", self, "I")
			Notifications.AddNotification(MessageBox, _("This Box can't decode %s streams!") % sTagVideoCodec, type=MessageBox.TYPE_INFO, timeout=10)

		except Exception as e:
			printl(f"exception: {e}", self, "W")

	def __evPluginError(self):
		try:
			currPlay = self.session.nav.getCurrentService()
			message = currPlay.info().getInfoString(iServiceInformation.sUser + 12)
			printl(f"[PlexPlayer] PluginError {message}", self, "I")
			self.notifyPluginError(message)

		except Exception as e:
			printl(f"exception: {e}", self, "W")

	def notifyPluginError(self, message):
		"""Tells the user what the 4097 service reports as its error. On a box
		with no GStreamer video sink that report names the video's codec ("H.265
		decoder not available"), and it is not the codec: say what is missing.
		Once per player: the service raises its error again after every seek,
		and keeps it until the end of the stream."""

		if isMissingVideoSinkError(message):
			printl("this box has no GStreamer video sink", self, "W")
			if self.missingVideoSinkNotified:
				return
			self.missingVideoSinkNotified = True
			text = _("The video cannot be shown: the package gstreamer1.0-plugin-dvbmediasink is missing on this receiver.\nInstall it from the feed and restart the interface.")
			timeout = 30  # there is a package name to take down
		else:
			text = _("Your Box can't decode this video stream!\n%s") % message
			timeout = 10
		Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO, timeout=timeout)

	def __evEOF(self):
		printl("got evEOF", self, "W")

		try:
			err = self.session.nav.getCurrentService().info().getInfoString(iServiceInformation.sUser + 12)
			printl(f"Error: {err}", self, "W")

			if err != "":
				self.notifyPluginError(err)

		except Exception as e:
			printl(f"exception: {e}", self, "W")

	def seekWatcher(self, *args):
		"""One attempt at the resume seek. Repeated by the eTimer, not here.

		This runs on the enigma2 MAIN LOOP: despite its name the watcher is
		an eTimer, not a thread. It used to hold a `while` loop with a
		sleep(1) in it, which froze the whole GUI for as long as the resume
		took - key presses were simply dropped, and if the decoder never
		reported a position (which is what happens on transcoded HLS on some
		images) resumeStamp was never cleared and the loop never ended, so
		the GUI stayed frozen until the image's hang detector killed enigma2.
		The timer already repeats every 900ms, so one attempt per call is
		all that was ever needed.
		"""

		if self.resumeStamp is None:
			# nothing left to do: stop repeating
			if self.seekwatcherThread is not None:
				self.seekwatcherThread.stop()
			printl("seekWatcher finished", self, "I")
			return

		try:
			self.seekToStartPos()
		except Exception as e:
			printl(f"stopping due to exception in seektostartpos, eg. stopped playback before ready ...{e}", self, "W")
			if self.seekwatcherThread is not None:
				self.seekwatcherThread.stop()

	def seekToStartPos(self):
		try:
			if self.resumeStamp is not None:
				service = self.session.nav.getCurrentService()
				seek = service and service.seek()
				if seek is not None:

					# only assigned when getLength() succeeds, and it is used
					# further down in a log line - without this default a
					# failing getLength() raised NameError there, the except
					# below swallowed it, and the resume was lost with nothing
					# but a warning (found by the DreamFin fork, same code)
					length = None

					r = seek.getLength()
					if not r[0]:
						printl("got duration", self, "D")
						if r[1] == 0:
							printl("duration 0", self, "D")
							return
						length = r[1]

					r = seek.getPlayPosition()
					if not r[0]:
						printl(f"playbacktime {r[1]}", self, "D")

						if r[1] < 90000:  # the first second

							self.mhSeekHack += 1
							if self.mhSeekHack < 5:

								printl(f"do not seek yet (mhSeekHack:{self.mhSeekHack}) {r[1]}", self, "D")
								return

							self.mhSeekHack = 0
					else:
						return

					elapsed = self.resumeStamp * 90000
					printl(f"seeking to {self.resumeStamp}s length {length} ", self, "D")

					self.doSeek(int(elapsed))
					self.resumeStamp = None

		except Exception as e:
			printl(f"exception: {e}", self, "W")

	def bufferFull(self):
		# the seek state is left alone: a pause or winding ended by itself as
		# soon as the buffer was full, or the bar was called up in a pause.
		# Nor is a timer started that runs: it would never get to its report
		# while the buffer goes on telling how full it is
		if self.timelineWatcher is not None and not self.timelineWatcher.isActive():
			self.timelineWatcher.start(TIMELINE_INTERVAL_MS, False)

	def bufferEmpty(self):
		if self.timelineWatcher is not None:
			self.timelineWatcher.stop()

	def leavePlayer(self):
		self.leavePlayerConfirmed(True)

	def exitFunction(self):
		mode = config.plugins.dreamplex.exitFunction.value
		if mode == "2" and self.loading is None and self.currentIndex in self.playerData:
			self.playerData[self.currentIndex]["playbackClock"] = self.playbackClock
			self.close((True, (self.playerData, self.ptr, self.id, self.currentIndex)))

		elif mode != "0":  # while a title is loading there is nothing to go on with
			self.leavePlayer()

	def onPlayerClosed(self):
		"""No timer may outlive the player."""
		config.misc.standbyCounter.removeNotifier(self.onStandby)
		self.stopWatchers()
		self.endWinding()

	def stopWatchers(self):
		for watcher in (self.seekwatcherThread, self.subtitleWatcher, self.audioWatcher, self.timelineWatcher, self.transcoderHeartbeat, self.skipTimer):
			if watcher is not None:
				watcher.stop()

	def onStandby(self, configElement):
		"""
		The sleep timer or the power key: the service is stopped already. The
		server hears it now, the player closes when the receiver is back.
		"""
		if not self.isOver:
			self.isOver = True
			self.stopWatchers()
			self.reportEnd()
			self.loading = object()  # an answer on its way must not start to play now
			# else the stream starts again from the beginning on the way out
			if Standby.inStandby is not None and hasattr(Standby.inStandby, "prev_running_service"):
				Standby.inStandby.prev_running_service = None

	def leaveAfterStandby(self):
		if self.isOver:
			self.session.nav.stopService()
			self.close((False, ))

	def leavePlayerConfirmed(self, answer):
		# the resume watcher must not outlive the player: it keeps firing on
		# the main loop while resumeStamp is set, and nothing else stops it
		if self.seekwatcherThread is not None:
			self.seekwatcherThread.stop()

		self.reportEnd(answer == "EOF")

		if self.tempPoster is not None and fileExists(self.tempPoster):
			remove(self.tempPoster)

		self.stopWatchers()

		# we stop playback here
		self.session.nav.stopService()

		self.isOver = True
		if self.execing:
			self.close((False, ))
		# else a menu is open, enigma2 only closes the screen on top: leaveAfterStandby()

	def doEofInternal(self, playing):
		# winding to the end tells it twice, and the next title may be on its way
		if self.isOver or self.loading is not None:
			return

		if self.autoPlayMode:
			if not self.nextPlaylistEntryAvailable():
				self.leavePlayerConfirmed("EOF")
			else:
				#start next file
				self.playNextEntry(EOF=True)
		else:
			self.leavePlayerConfirmed("EOF")

	def nextPlaylistEntryAvailable(self):
		return self.currentIndex < self.listCount  # listCount is the last index

	def reportEnd(self, EOF=False):
		# not again while the next title loads: the position of the clock would
		# take the place of the one the title before was left at
		if self.loading is None:
			self.handleProgress(EOF)
			if self.playbackType == "1":
				self.stopTranscoding()

	def handleProgress(self, EOF=False):
		# this playback is over, whatever is found out below: its progress
		# report still waiting to leave is thrown away and none is taken after
		# this. Here, and not next to the stop report - there are ways out of
		# this function that send no stop report at all
		library, playback = self.plexInstance, self.reportsPlayback
		sessionReports.close(playback)

		# ... and the next title of a list starts out not paused: left set, its
		# service start would pass for the end of a pause and report the new
		# title before its report timer has been set up
		self.reportedPaused = False

		try:
			# decoder when valid, own clock in HLS - reading the decoder
			# blindly used to leave currentTime negative here, which fell
			# through to the "end of file" branch below and scrobbled the
			# media as watched without anybody having watched it
			currentTime = self.getPlaybackPosition()
			totalTime = self.getMediaDuration()
			valid = currentTime is not None and currentTime > 0 and totalTime > 0

			if EOF and valid:
				if currentTime < totalTime * END_OF_TITLE:
					printl(f"the stream ended after {currentTime} of {totalTime} secs, not the title", self, "W")
					EOF = False
				else:
					# the server takes a title for watched by its position
					currentTime = totalTime

			if not EOF and not valid:
				printl("no valid play position, reporting nothing", self, "D")
				return

			if currentTime is None:
				currentTime = 0
			printl("progress data available, ...", self, "D")

			if not EOF and currentTime is not None and currentTime > 0 and totalTime is not None and totalTime > 0:
				progress = currentTime / float(totalTime / 100.0)
				printl(f"played time is {currentTime} secs of {totalTime} @ {progress}%", self, "I")
			else:
				progress = 100
				printl("End of file reached", self, "D")

			# the reports below are sent while leaving the player: we do not
			# need their answer, so never block the GUI waiting for them
			if self.timelineWatcher is not None:
				self.timelineWatcher.stop()

				# closes the session on the server side: without it the box
				# lingers in the dashboard until the entry times out. Queued
				# behind whatever report is on its way, so the server gets
				# them in this order
				urlPath = self.buildTimelineUrl("stopped", currentTime, totalTime)
				sessionReports.send(lambda url=urlPath: library.doRequest(url))

			#Legacy PMS Server server support before MultiUser version v0.9.8.0 and if we are not connected via plex.tv
			else:

				http = self.plexInstance.http

				if currentTime < 30 and not EOF:
					printl("Less that 30 seconds, will not set resume", self, "I")

				#If we are less than 95% complete, store resume time
				elif progress < 95:
					printl("Less than 95% progress, will store resume time", self, "I")
					progressUrl = f"{http}://{self.server}/:/progress?key={self.id}&identifier=com.plexapp.plugins.library&time={currentTime * 1000}"
					sessionReports.send(lambda url=progressUrl: library.doRequest(url))

				#Otherwise, mark as watched
				else:
					printl("Movie marked as watched. Over 95% complete", self, "I")
					scrobbleUrl = f"{http}://{self.server}/:/scrobble?key={self.id}&identifier=com.plexapp.plugins.library"
					sessionReports.send(lambda url=scrobbleUrl: library.doRequest(url))

		except Exception:
			printl("no progress data maybe playback never started, returning ...", self, "D")
			return

	def keepTranscoderAlive(self):
		# periodic ping: must not stall playback if the server is slow. Not
		# through the queue of session reports: it says nothing about where
		# the playback is, and one every ten seconds must never pile up in
		# front of a stop report on a slow server
		http = self.plexInstance.http
		pingUrl = f"{http}://{self.server}/video/:/transcode/universal/ping?session={self.transcodingSession}"
		fireAndForget(lambda url=pingUrl: self.plexInstance.doRequest(url))

	def stopTranscoding(self):
		# sent while leaving playback: no answer needed, never block on it.
		# Through the queue, so it reaches the server after the stop report
		library = self.plexInstance
		http = library.http
		if self.universalTranscoder:
			stopUrl = f"{http}://{self.server}/video/:/transcode/universal/stop?session={self.transcodingSession}"
		else:
			stopUrl = f"{http}://{self.server}/video/:/transcode/segmented/stop?session={self.transcodingSession}"

		sessionReports.send(lambda url=stopUrl: library.doRequest(url))

	def isPlaying(self):
		return self.seekstate in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE)

	def startAudioWatcher(self):
		if config.plugins.dreamplex.autoLanguage.value:
			self.audioAttempts = AUDIO_ATTEMPTS
			if self.audioWatcher is None:
				self.audioWatcher = eTimer()
				self.audioWatcher.callback.append(self.audioTrackWatcher)
			self.audioWatcher.start(AUDIO_INTERVAL_MS, False)

	def audioTrackWatcher(self):
		self.audioAttempts -= 1
		if self.setAudioTrack() or self.audioAttempts <= 0:
			self.audioWatcher.stop()

	def getMediaDuration(self):
		"""Length in seconds, from the metadata rather than the decoder.

		getPlayLength() has nothing to say about a transcoded HLS stream,
		so the only reliable source is what the server told us about the
		media when it was opened.
		"""
		try:
			duration = int(self.videoData.get("duration", 0))
		except (AttributeError, TypeError, ValueError):
			return 0

		if duration > 0:
			return int(duration / 1000)  # plex reports milliseconds

		# no metadata: fall back to the decoder, which is right for a
		# plain file even if it is useless for HLS
		try:
			length = self.getPlayLength()
			if length[0] == 0 and length[1] > 0:
				return int(length[1] / 90000)
		except Exception:
			pass

		return 0

	def getPlaybackPosition(self):
		"""Seconds into the media: the decoder when it knows, our clock when
		it does not.

		getPlayPosition() returns (result, pts) and the pts only means
		something when result is 0 - which in transcoded HLS is never, so
		there the PlaybackClock estimate is all there is. When the decoder
		IS valid (plain files) it wins and the clock is resynced to it.

		A valid answer of zero is not an answer either. With a file played
		directly the decoder says (0, 0) for as long as a pause lasts, from
		the very first read after it, and goes on saying so for the first
		moments after the pause ends (measured by the DreamFin fork, which
		shares this player, on OpenATV 7.6 with GStreamer 1.28). Believed,
		that reported the pause at zero, dragged the clock there too - so the
		end of the pause was reported at zero and counting - and left a stop
		made during the pause without its report: handleProgress() takes a
		position of zero for no position at all. It is the same zero a title
		started at its resume point gives before the jump there has run.

		The clock knows better in all three: it stands still during a pause
		(onSeekStateChanged()), the decoder set it just before the pause
		(pauseService()), it starts at the resume point, and a jump moves it
		(doSeek(), doSeekRelative()). In the first second of a title played
		from the start the clock says zero by itself.
		"""
		try:
			position = self.getPlayPosition()
			if position[0] == 0:
				seconds = int(position[1] / 90000)
				if seconds > 0:
					if self.playbackClock is not None:
						self.playbackClock.syncTo(seconds)
					return seconds
		except Exception:
			pass

		if self.playbackClock is not None:
			return self.playbackClock.tell()

		return None

	def doSeek(self, pts):
		# keep the clock on the jump target, otherwise every resume or
		# absolute seek in HLS would leave the estimate at the old spot
		# - but not when enigma2 turns the jump down
		if self.playbackClock is not None and pts is not None and pts >= 0 and self.getSeek() is not None:
			self.playbackClock.syncTo(int(pts / 90000))

		super(DP_Player, self).doSeek(pts)

	def doSeekRelative(self, pts):
		if self.playbackClock is not None and pts is not None and self.getSeek() is not None:
			self.playbackClock.add(int(pts / 90000))

		super(DP_Player, self).doSeekRelative(pts)

	def buildTimelineUrl(self, state, currentTime, totalTime):
		"""Timeline report the server builds its "now playing" entry from.

		`identifier` and `X-Plex-Session-Identifier` are what upstream left
		out: without them the server still moves the resume point, but it
		never shows the box as playing anything.
		"""
		urlPath = f"{self.plexInstance.http}://{self.server}/:/timeline?containerKey=/library/sections/onDeck"
		urlPath += "&identifier=com.plexapp.plugins.library"
		urlPath += f"&key=/library/metadata/{self.id}&ratingKey={self.id}"
		urlPath += f"&state={state}"
		urlPath += f"&time={currentTime * 1000}&duration={totalTime * 1000}"

		if self.playSessionID:
			urlPath += f"&X-Plex-Session-Identifier={self.playSessionID}"

		return urlPath

	def updateTimeline(self):
		try:
			# decoder position when valid, own clock in transcoded HLS -
			# upstream read the decoder blindly and reported garbage like
			# time=-60002501940670000, which the server drops on the floor
			currentTime = self.getPlaybackPosition()

			# the length has to come from the metadata: a transcoded HLS
			# stream does not report one, so getPlayLength() answers with
			# garbage there and asking it would silence every report
			totalTime = self.getMediaDuration()

			if currentTime is None or totalTime <= 0:
				printl("no position or duration to report", self, "D")
				return True

			progress = int((float(currentTime) / float(totalTime)) * 100)
		except Exception:
			return None

		if self.calculateEndingTime:
			try:
				endingTime = localtime(time() + (totalTime - currentTime))
			except Exception as e:
				printl(f"something went wrong with ending time -> {e}", self, "D")
				endingTime = localtime()

			self["endingTime"].setText(strftime("%H:%M:%S", endingTime))
		else:
			self["endingTime"].hide()

		try:
			printl(f"currentTime: {currentTime}", self, "C")
			printl(f"totalTime: {totalTime}", self, "C")

			# only a real pause is "paused"; everything else - playing,
			# buffering (throttled server), fast forward - is the user
			# watching, so report "playing". The old code only accepted
			# SEEK_STATE_PLAY and dropped every report while the server
			# throttled, which is most of a well-buffered stream
			if self.seekstate == self.SEEK_STATE_PAUSE:
				state = "paused"
			else:
				state = "playing"

			printl(f"Movies {state.upper()} time: {currentTime} secs of {totalTime} @ {progress}%", self, "D")

			# this runs on a timer WHILE playing: a slow server here would
			# stutter the GUI on every tick, so it goes out in the background.
			# Through the queue, under the key of this playback: one report
			# at a time, in order, and none once the playback is closed
			urlPath = self.buildTimelineUrl(state, currentTime, totalTime)
			library, playback = self.plexInstance, self.reportsPlayback
			sessionReports.sendProgress(playback, lambda url=urlPath: library.doRequest(url))

		except Exception as e:
			printl(f"exception: {e}", self, "E")
			return False

		return True

	def getPlayerState(self):
		params = {}

		try:
			currentTime = self.getPlaybackPosition() or 0
			totalTime = self.getMediaDuration() or 0

			params["duration"] = str(int(totalTime * 1000))

			params["progress"] = str(int(currentTime * 1000))

			if self.seekstate == self.SEEK_STATE_PAUSE:
				params["state"] = "paused"
			elif self.seekstate == self.SEEK_STATE_STOP:
				params["state"] = "stopped"
			else:  # also while winding
				params["state"] = "playing"

			params["lastKey"] = f"/library/metadata/{self.id}"

			host, separator, port = self.plexInstance.g_currentServer.rpartition(":")
			params["server"] = (self.plexInstance.http, host, port, self.plexInstance.g_serverConfig.machineIdentifier.value)

			return params

		except Exception:
			return False

	def getPlayer(self):
		ret = None

		if self.seekstate != self.SEEK_STATE_STOP:
			ret = {}
			if self.getMediaType() == "video":
				player = {}
				player['playerid'] = 1
				player['type'] = "video"
				ret["video"] = player

		return ret

	def getMediaType(self):
		return "video"

	def setAudioTrack(self):
		"""
		Switch to the first audio track in the language of the receiver.

		@return: True when there is nothing left to do
		"""
		done = False
		try:
			tracks = self.getServiceInterface("audioTracks")
			count = tracks.getNumberOfTracks() if tracks else 0
			if count:
				wanted = self.getLanguageName(language.getLanguage()[:2])
				names = [self.getLanguageName(tracks.getTrackInfo(x).getLanguage()) for x in range(count)]
				printl(f"audio tracks: {names} wanted: {wanted}", self, "D")
				current = tracks.getCurrentTrack()
				if wanted in names and (not 0 <= current < count or names[current] != wanted):
					tracks.selectTrack(names.index(wanted))
				done = True
		except Exception as e:
			printl(f"audioTrack exception: {e}", self, "W")
			done = True
		return done

	def getLanguageName(self, code):
		return players.getLanguageName(code)

	def getServiceInterface(self, iface):
		service = self.session.nav.getCurrentService()  # self.service
		if service:
			attr = getattr(service, iface, None)
			if callable(attr):
				return attr()

		return None

	def seekToMinute(self, minutes):
		# the dialog can be cancelled, which answers None
		if minutes is None:
			printl("minute input cancelled", self, "D")
			return

		try:
			seconds = max(0, int(minutes) * 60)
		except (TypeError, ValueError):
			printl(f"not a usable minute: {minutes}", self, "W")
			return

		# never past the end of the media
		totalTime = self.getMediaDuration()
		if totalTime > 0 and seconds > totalTime:
			printl(f"clamping {seconds} to the end of the media ({totalTime})", self, "D")
			seconds = totalTime

		# jump straight away instead of going through seekToStartPos(): that
		# one refuses to seek until the decoder reports where it is, and on
		# transcoded HLS it never does, so the jump was dropped in silence -
		# the minute dialog worked and nothing happened. seekToStartPos()
		# stays as it is: its retry logic is right for resuming AT START.
		printl(f"seeking to minute {minutes} ({seconds}s)", self, "I")
		self.doSeek(seconds * 90000)

	def seekManual(self):
		self.session.openWithCallback(self.seekToMinute, MinuteInput)

	def getPlayLength(self):
		return self.seek.getLength()

	def getPlayPosition(self):
		try:
			return self.seek.getPlayPosition()
		except Exception:
			return None

	def buildPosterData(self):
		mediaPath = config.plugins.dreamplex.mediafolderpath.value
		image_prefix = Singleton().getPlexInstance().getServerName().lower()

		self.poster_postfix = f"_poster_{self.width}x{self.height}_v2.jpg"

		# an episode shows the cover of its season, the picture of the episode
		# must not be stored as that
		data = self.selection[1]
		url = data.get("parentThumb", "") if self.isShow else ""
		if url:
			image_id = self.show_id
		else:
			image_id = self.media_id
			url = data.get("art" if self.isShow else "thumb", "")

		self.whatPoster = f"{mediaPath}{image_prefix}_{image_id}{self.poster_postfix}"
		printl(f"what poster: {self.whatPoster}", self, "D")

		if fileExists(self.whatPoster):
			self.showPoster()
		else:
			self["poster"].hide()
			self.ptr = None
			if url:
				url = url.replace("&width=999&height=999", f"&width={self.width}&height={self.height}")
				downloadToFile(url, self.whatPoster, self.plexInstance.get_hTokenForServer(data["server"]), self.onPosterLoaded, self)

	def preparePosterForExternalUsage(self):
		tempPath = config.plugins.dreamplex.logfolderpath.value
		self.tempPoster = f"{tempPath}dreamplex.jpg"

		try:
			copy2(self.whatPoster, self.tempPoster)
		except Exception as e:
			printl(f"error copy poster from '{self.whatPoster}' to '{self.tempPoster}' / '{e}'", self, "D")
