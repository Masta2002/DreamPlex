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
from collections import deque
from shlex import quote
from threading import Lock, Thread
from time import sleep
from urllib.parse import urlparse

from enigma import ePythonMessagePump

from Screens.MessageBox import MessageBox
from Tools import Notifications

from Components.Label import Label
from Components.ActionMap import ActionMap
from Components.config import config
from Components.ScrollLabel import ScrollLabel
from Components.Pixmap import Pixmap

from Screens.Screen import Screen

from Tools.Directories import fileExists

from .DP_PlexLibrary import PlexLibrary
from .DP_SystemInfo import systemInfo
from .DP_ViewFactory import getViews, getGuiElements
from .DPH_Singleton import Singleton
from .DPH_ScreenHelper import DPH_ScreenHelper, DPH_PlexScreen

from .__common__ import printl2 as printl, downloadToFile, isValidSize, getSkinResolution
from . import _  # _ is translation


class DPS_Syncer(Screen, DPH_ScreenHelper, DPH_PlexScreen):

	_mode = None

	def __init__(self, session, mode, serverConfig=None):
		Screen.__init__(self, session)
		DPH_ScreenHelper.__init__(self)
		DPH_PlexScreen.__init__(self)

		self.guiElements = getGuiElements()

		self.initScreen("syncer")
		self.serverConfig = serverConfig

		self.resolution = getSkinResolution()

		if serverConfig is not None:
			# now that we know the server we establish global plexInstance
			self.plexInstance = Singleton().getPlexInstance(PlexLibrary(self.session, self.serverConfig))

		# we are "sync" or "render"
		self._mode = mode

		# we use the global g_mediaSyncerInfo.instance to take care only having one instance
		self.mediaSyncerInfo = g_mediaSyncerInfo.instance

		self["output"] = ScrollLabel()
		self["progress"] = Label()

		# we use this counter to reset scorll label every x entries to stay responsive
		self.counter = 0

		self.setTitle(_("Server Syncer"))

		self["btn_greenText"] = Label()
		if self._mode == "sync":
			self["btn_greenText"].setText(_("Start Sync"))
		else:
			self["btn_greenText"].setText(_("Start Rendering"))
		self["btn_green"] = Pixmap()

		self["btn_blueText"] = Label()
		self["btn_blueText"].setText(_("Background"))
		self["btn_blue"] = Pixmap()

		self["btn_redText"] = Label()
		self["btn_redText"].setText(_("Abort"))
		self["btn_red"] = Pixmap()

		self["setupActions"] = ActionMap(["DPS_Syncer"],
		{
			"red": self.keyRed,
			"blue": self.keyBlue,
			"yellow": self.keyYellow,
			"green": self.keyGreen,
			"bouquet_up": self.keyBouquetUp,
			"bouquet_down": self.keyBouquetDown,
			"cancel": self.exit,
		}, -2)

		# not onShown: that comes again after each message, and wiped the output
		self.onFirstExecBegin.append(self.finishLayout)
		self.onClose.append(self.__onClose)

	def finishLayout(self):
		self.setTitle(_("Server Syncer"))

		# first we set the pics for buttons
		self.setColorFunctionIcons()

		if self.miniTv:
			self.initMiniTv()

		if self._mode == "sync":
			self.mediaSyncerInfo.setPlexInstance(self.plexInstance)
			self.mediaSyncerInfo.setServerConfig(self.serverConfig)

		# first we have to check if we are running in another mode
		isRunning = self.mediaSyncerInfo.isRunning()
		if isRunning:
			currentMode = self.mediaSyncerInfo.getMode()
			printl(f"currentMode: {currentMode}", self, "D")
			printl(f"_mode: {self._mode}", self, "D")

			if currentMode != self._mode:
				if self._mode == "render":
					text = _("Can not start renderer because there is still a syncer running.")
				else:
					text = _("Can not start syncer because there is still a renderer running.")
				self.session.open(MessageBox, text, MessageBox.TYPE_INFO)
				printl("detected another run of syncer", self, "D")
				self.close()
				return

		printl(f"self.mediaSyncer: {self.mediaSyncerInfo}", self, "D")
		self.mediaSyncerInfo.setCallbacks(self.callback_infos, self.callback_finished, self.callback_progress)
		self.mediaSyncerInfo.setMode(self._mode)

		self.updateButtons()

		if self._mode == "render" and not isRunning:
			if self.resolution != "HD":
				msg_text = _("Please note to run at least once the sync media function within the server menu.\nThis will download the needed files in the right size of 1920x1080.")
			else:
				msg_text = _("Please note to run at least once the sync media function within the server menu.\nThis will download the needed files in the right size of 1280x720.")

		elif self._mode == "sync" and not isRunning:
			if self.resolution != "HD":
				msg_text = _("This will download all media from the selected server.\n\nAdditional to this we download the pictures in 1920x1080 for better fullscreen backdrops.")
			else:
				msg_text = _("This will download all media from the selected server.\n\nAdditional to this we download the pictures in 1280x720 for better fullscreen backdrops.")
		else:
			msg_text = _("Reconnecting to background task ...\n")

		self["output"].setText(msg_text)

	def __onClose(self):
		self.mediaSyncerInfo.setCallbacks(None, None, None)

	def updateButtons(self):
		"""Between the red key and the end of the thread there is nothing to press."""
		isRunning = self.mediaSyncerInfo.isRunning()
		isActive = isRunning and not self.mediaSyncerInfo.isCancelled()
		for name, isWanted in (("btn_green", not isRunning), ("btn_red", isActive), ("btn_blue", isActive)):
			for widget in (self[name], self[f"{name}Text"]):
				if isWanted:
					widget.show()
				else:
					widget.hide()

	def keyRed(self):
		if self.mediaSyncerInfo.isRunning() and not self.mediaSyncerInfo.isCancelled():
			self.cancel()
			self.updateButtons()

	def keyYellow(self):
		pass

	def keyBlue(self):
		if self.mediaSyncerInfo.isRunning():
			self.close(1)
		else:
			self.close(0)

	def keyGreen(self):
		if not self.mediaSyncerInfo.isRunning():
			self.doMediaSync()
			self.updateButtons()

	def keyBouquetUp(self):
		self["output"].pageUp()

	def keyBouquetDown(self):
		self["output"].pageDown()

	def doMediaSync(self):
		self.mediaSyncerInfo.startSyncing()

	def callback_infos(self, info):
		self.counter += 1

		if self.counter > 100:
			self["output"].setText(f"{info}\n")
			self.counter = 0
		else:
			self["output"].appendText(f"{info}\n")

		self["output"].lastPage()

	def callback_progress(self, info):
		self["progress"].setText(info)

	def callback_finished(self):
		if not self.mediaSyncerInfo.isCancelled():
			self["output"].appendText(_("\n\nFinished"))
		self.updateButtons()

	def cancel(self):
		self.mediaSyncerInfo.cancel()
		self["output"].appendText(_("\n\nCancelled!") + "\n")  # lines of the thread can still follow

	def exit(self):
		if not self.mediaSyncerInfo.isRunning() or self.mediaSyncerInfo.isCancelled():
			self.close(0)
		else:
			self.session.openWithCallback(self.askForBackground, MessageBox, _("Sync or Renderer is still running!\nContinue in background?"), MessageBox.TYPE_YESNO)

	def askForBackground(self, answer):
		if answer:
			self.close(1)


class MediaSyncerInfo:
	instance = None

	def __init__(self):
		assert not MediaSyncerInfo.instance, "only one MediaSyncerInfo instance is allowed!"
		MediaSyncerInfo.instance = self  # set instance
		self.syncer = None
		self.running = False
		self.backgroundMediaSyncer = None

		self.callback_infos = None
		self.callback_finished = None
		self.callback_progress = None
		self.mode = None
		self.serverConfig = None
		self.plexInstance = None

	def startSyncing(self):
		if not self.running:
			self.backgroundMediaSyncer = BackgroundMediaSyncer()

			self.backgroundMediaSyncer.MessagePump.recv_msg.get().append(self.gotThreadMsg)
			self.backgroundMediaSyncer.ProgressPump.recv_msg.get().append(self.gotThreadProgressMsg)

			self.backgroundMediaSyncer.setMode(self.mode)

			if self.mode == "sync":
				self.backgroundMediaSyncer.setServerConfig(self.serverConfig)
				self.backgroundMediaSyncer.setPlexInstance(self.plexInstance)

			self.backgroundMediaSyncer.startSyncing()
			self.running = True

	# the pump hands over msg, it is not used
	def gotThreadMsg(self, msg):
		_msg = self.backgroundMediaSyncer.Message.pop()
		self.infoCallBack(_msg[1])

		if _msg[0] == THREAD_FINISHED:
			# clean up
			self.backgroundMediaSyncer.MessagePump.recv_msg.get().remove(self.gotThreadMsg)
			self.backgroundMediaSyncer.ProgressPump.recv_msg.get().remove(self.gotThreadProgressMsg)

			self.running = False
			self.done()

	# the pump hands over msg, it is not used
	def gotThreadProgressMsg(self, msg):
		_msg = self.backgroundMediaSyncer.Progress.pop()
		self.progressCallBack(_msg[1])

	def setCallbacks(self, callback_infos, callback_finished, callback_progress):
		self.callback_infos = callback_infos
		self.callback_finished = callback_finished
		self.callback_progress = callback_progress

	def setMode(self, mode):
		self.mode = mode

	def getMode(self):
		return self.mode

	def setServerConfig(self, serverConfig):
		self.serverConfig = serverConfig

	def setPlexInstance(self, plexInstance):
		self.plexInstance = plexInstance

	def isRunning(self):
		printl(f"running: {self.running}", self, "D")

		return self.running

	def isCancelled(self):
		return self.backgroundMediaSyncer is not None and self.backgroundMediaSyncer.cancel

	def infoCallBack(self, text):
		printl(f"Message: {text}", self, "D")
		if text and self.callback_infos:
			self.callback_infos(text)

	def progressCallBack(self, text):
		printl(f"Message: {text}", self, "D")
		if text and self.callback_progress:
			self.callback_progress(text)

	def done(self):
		if self.callback_finished is not None:
			printl(f"callback_finished: {self.callback_finished}", self, "D")
			self.callback_finished()

		if self.isCancelled():
			printl("aborted, nothing to announce", self, "D")
		elif self.mode == "render":
			Notifications.AddNotification(MessageBox, _("DreamPlex: Rendering finished!\n"), type=MessageBox.TYPE_INFO, timeout=0)
		else:
			Notifications.AddNotification(MessageBox, _("DreamPlex: Mediasync finished!\n"), type=MessageBox.TYPE_INFO, timeout=0)

	def cancel(self):
		# it runs until the thread says so: a second one started meanwhile got the messages of the first
		if self.backgroundMediaSyncer and self.running:
			self.backgroundMediaSyncer.Cancel()


# !!! important !!!!
# this is a singleton implementation so that there is only one instance of this class
# it can be also imported from other classes with from file import g_mediaSyncerInfo
g_mediaSyncerInfo = MediaSyncerInfo()


class BackgroundMediaSyncer(Thread):

	downloadHeaders = None
	cancel = False

	def __init__(self):
		Thread.__init__(self)
		self.messages = ThreadQueue()
		self.messagePump = ePythonMessagePump()

		self.progress = ThreadQueue()
		self.progressPump = ePythonMessagePump()

		self.resolution = getSkinResolution()

		self.running = False

	def getMessagePump(self):
		return self.messagePump

	def getMessageQueue(self):
		return self.messages

	def getProgressPump(self):
		return self.progressPump

	def getProgressQueue(self):
		return self.progress

	def setMode(self, mode):
		self.mode = mode

	def setServerConfig(self, serverConfig):
		self.serverConfig = serverConfig

	def setPlexInstance(self, plexInstance):
		self.plexInstance = plexInstance

	def Cancel(self):
		self.cancel = True

	#PROPERTIES
	MessagePump = property(getMessagePump)
	Message = property(getMessageQueue)

	ProgressPump = property(getProgressPump)
	Progress = property(getProgressQueue)

	def startSyncing(self):
		# Once a thread object is created, its activity must be started by calling the thread’s start() method.
		# This invokes the run() method in a separate thread of control.
		self.start()
		printl(f"mode: {self.mode}", self, "D")

	def run(self):
		if self.mode == "render":
			self.renderBackdrops()

		elif self.mode == "sync":
			self.syncMedia()

	def renderBackdrops(self):
		self.running = True

		missing = systemInfo.getMissingVideoTools()
		if missing:
			self.running = False
			self.messages.push((THREAD_FINISHED, "\n\n" + _("The videos can not be made, these programs are missing: %s\n\nSystem > System check installs the package %s.\nPress Exit to close.") % (", ".join(missing), "mjpegtools")))
			self.messagePump.send(0)
			return

		if self.resolution != "HD":
			msg_text = _("\n\nStarting to search for picture files with 1920x1080 in its name ...")
		else:
			msg_text = _("\n\nStarting to search for picture files with 1280x720 in its name ...")
		self.messages.push((THREAD_WORKING, msg_text))
		self.messagePump.send(0)

		import math
		import glob
		import subprocess

		try:
			from PIL import Image
		except Exception as e:
			printl(f"Error: {e}", self, "D")
			self.running = False
			self.messages.push((THREAD_FINISHED, _("Error!\nError-message:%s\nPress Exit to close.") % e))
			self.messagePump.send(0)
			return

		if self.resolution != "HD":
			resolutionString = "*1920x1080_v2.jpg"
			searchString = "1920x1080_v2.jpg"
		else:
			resolutionString = "*1280x720_v2.jpg"
			searchString = "1280x720_v2.jpg"

		self.count = len(glob.glob(resolutionString, root_dir=config.plugins.dreamplex.mediafolderpath.value))

		msg_text = _("\n\nFiles found: ") + str(self.count)
		self.messages.push((THREAD_WORKING, msg_text))
		self.messagePump.send(0)
		sleep(0.5)

		if int(self.count) > 0:
			self.currentIndex = 0
			for myFile in glob.glob(resolutionString, root_dir=config.plugins.dreamplex.mediafolderpath.value):
				sleep(0.2)
				self.currentIndex += 1
				if self.cancel:
					break
				try:
					# first we check for images in the right size
					if searchString in myFile:
						# if we got one we remove the .jpg at the end to check if there was a backdropmovie generated already
						myFileWoExtension = myFile[:-4]
						extension = str.upper(myFile[-3:])
						if extension == "JPG":
							extension = "JPEG"
						imageLocationWoExtension = config.plugins.dreamplex.mediafolderpath.value + myFileWoExtension

						# location string
						videoLocation = f"{imageLocationWoExtension}.m1v"
						# check if backdrop video exists
						if fileExists(videoLocation):
							msg_text = _("backdrop video exists under the location ") + self.getCounter()
							self.messages.push((THREAD_WORKING, msg_text))
							self.messagePump.send(0)
							continue
						else:
							msg_text = _("trying to render backdrop now ...: ") + self.getCounter()
							self.messages.push((THREAD_WORKING, msg_text))
							self.messagePump.send(0)

							# now we check if we are jpeg or png
							imageLocation = config.plugins.dreamplex.mediafolderpath.value + myFile

							i = Image.open(imageLocation)

							data = i.size
							printl(f"data: {data}", self, "D")

							myType = i.format
							printl(f"myType: {myType}", self, "D")

							if myType == "JPEG":
								renderCommand = "jpeg2yuv"

							elif myType == "PNG":
								renderCommand = "png2yuv"

							else:
								msg_text = _("skipping because unsupported image type. ") + self.getCounter()
								self.messages.push((THREAD_WORKING, msg_text))
								self.messagePump.send(0)
								continue

							xValid, xResult = isValidSize(i.size[0])
							yValid, yResult = isValidSize(i.size[1])

							printl(f"xValid: {xValid}", self, "D")
							printl(f"yValid: {yValid}", self, "D")

							if not xValid or not yValid:
								xResult = math.ceil(xResult) * 16
								yResult = math.ceil(yResult) * 16
								newSize = (int(xResult), int(yResult))
								resizedImage = i.resize(newSize)
								resizedImage.save(imageLocation, format=extension)

							printl(f"started rendering : {videoLocation}", self, "D")

							if self.resolution != "HD":
								cmd = f"{renderCommand} -v 0 -f 25 -n1 -I p -j {quote(imageLocation)} | mpeg2enc -v 0 -f 12 -x 1920 -y 1080 -a 3 -4 1 -2 1 -q 1 -H --level high -o {quote(videoLocation)}"
							else:
								cmd = f"{renderCommand} -v 0 -f 25 -n1 -I p -j {quote(imageLocation)} | mpeg2enc -v 0 -f 12 -x 1280 -y 720 -a 3 -4 1 -2 1 -q 1 -H --level high -o {quote(videoLocation)}"

							printl(f"cmd: {cmd}", self, "D")

							(status, response) = subprocess.getstatusoutput(cmd)

							if fileExists(videoLocation) and status == 0:
								printl(f"finished rendering myFile: {myFile}", self, "D")
							else:
								printl("File does not exist after rendering!", self, "D")
								printl(f"Error: {response}", self, "D")

								self.messages.push((THREAD_WORKING, _("Error: ") + f"{response}\n{imageLocation}"))
								self.messagePump.send(0)

								sleep(1)

								self.running = False
								self.cancel = True
								break

				except Exception as e:
					printl(f"Error: {e}", self, "D")
					self.messages.push((THREAD_WORKING, _("Error!\nError-message:%s") % e))
					self.messagePump.send(0)
		else:
			msg_text = _("\n\nNo Files found. Nothing to do!")
			self.messages.push((THREAD_WORKING, msg_text))
			self.messagePump.send(0)

			sleep(1)

		self.running = False
		if self.cancel:
			self.messages.push((THREAD_FINISHED, _("Process aborted.\nPress Exit to close.")))
		else:
			self.messages.push((THREAD_FINISHED, _("\n\nWe are done!")))

		self.messagePump.send(0)

	def getCounter(self):
		return f"({self.currentIndex}/{self.count}) "

	def prepareMediaVariants(self):
		# get params
		viewTypes = ["movies", "mixed", "shows", "music"]
		self.backdropVariants = []
		self.posterVariants = []

		for viewType in viewTypes:
			views = getViews(viewType)
			for viewParams in views:
				p_height = viewParams[2]["settings"]["posterHeight"]
				p_width = viewParams[2]["settings"]["posterWidth"]
				p_postfix = f"_poster_{p_width}x{p_height}_v2.jpg"
				variant = [p_height, p_width, p_postfix]

				if variant in self.posterVariants:
					printl("variant already exists", self, "D")
				else:
					self.posterVariants.append(variant)

				b_height = viewParams[2]["settings"]["backdropHeight"]
				b_width = viewParams[2]["settings"]["backdropWidth"]
				b_postfix = f"_backdrop_{b_width}x{b_height}_v2.jpg"
				variant = [b_height, b_width, b_postfix]

				if variant in self.backdropVariants:
					printl("variant already exists", self, "D")
				else:
					self.backdropVariants.append(variant)

		if self.resolution != "HD":
			l_height = "1080"
			l_width = "1920"
			l_postfix = "_backdrop_1920x1080_v2.jpg"
		else:
			# we use this for fullsize m1v backdrops that can be loaded to miniTv
			l_height = "720"
			l_width = "1280"
			l_postfix = "_backdrop_1280x720_v2.jpg"

		variant = [l_height, l_width, l_postfix]

		if variant in self.backdropVariants:
			printl("variant already exists", self, "D")
		else:
			self.backdropVariants.append(variant)

		printl(f"posterVariants: {self.posterVariants}", self, "D")
		printl(f"backdropVariants: {self.backdropVariants}", self, "D")

	def syncMedia(self):
		self.running = True
		msg_text = _("\n\nstarting ...")
		self.messages.push((THREAD_WORKING, msg_text))
		self.messagePump.send(0)

		self.movieCount = 0
		self.showCount = 0
		self.seasonCount = 0
		self.episodeCount = 0
		self.artistCount = 0
		self.albumCount = 0

		try:
			self.sectionList = self.getSections()
			self.sectionCount = len(self.sectionList)
			printl(f"sectionList: {self.sectionList}", self, "D")

			# get servername
			self.prefix = self.plexInstance.getServerName().lower()

			# prepare variants
			self.prepareMediaVariants()

			if not self.sectionList:
				# nothing was read, so nothing is done: say why, not "We did it"
				raise Exception(self.plexInstance.getLastErrorMessage())

			msg_text = _("\n\nFetching complete library data. This could take a while ...")
			self.messages.push((THREAD_WORKING, msg_text))
			self.messagePump.send(0)

			# in this run we gather only the information
			self.cylceThroughLibrary()

			printl(f"sectionCount {self.sectionCount}", self, "D")
			printl(f"movieCount {self.movieCount}", self, "D")
			printl(f"showCount  {self.showCount}", self, "D")
			printl(f"seasonCount {self.seasonCount}", self, "D")
			printl(f"episodeCount {self.episodeCount}", self, "D")
			printl(f"artistCount {self.artistCount}", self, "D")
			printl(f"albumCount {self.albumCount}", self, "D")

			# this run really fetches the data
			self.cylceThroughLibrary(dryRun=False)

			if self.cancel:
				self.messages.push((THREAD_FINISHED, _("Process aborted.\nPress Exit to close.")))
			else:
				self.messages.push((THREAD_FINISHED, _("We did it :-)")))

		except Exception as e:
			self.messages.push((THREAD_FINISHED, _("Error!\nError-message:%s\nPress Exit to close.") % e))
		finally:
			self.messagePump.send(0)

		self.running = False

	def getSections(self):
		"""With 'Summarize Servers' plex.tv gives a list of the servers first."""
		sections = []
		for section in self.plexInstance.getAllSections():
			if section[2] == "serverFilter":
				sections += self.plexInstance.getAllSections(serverFilterActive=section[3]["serverName"])
			else:
				sections.append(section)
		return sections

	def cylceThroughLibrary(self, dryRun=True):
		printl("cylceThroughLibrary", self, "S")

		for section in self.sectionList:
			# interupt if needed
			if self.cancel:
				break

			if self.serverConfig.syncMovies.value:
				if section[2] == "movieEntry":
					printl("movie", self, "D")
					movieUrl = section[3]["contentUrl"]

					if "/all" not in movieUrl:
						movieUrl += "/all"

					printl(f"movieUrl: {movieUrl}", self, "D")
					library, mediaContainer = self.plexInstance.getMoviesFromSection(movieUrl)

					if not dryRun:
						self.syncThrougMediaLibrary(library, myType="Movie")
					else:
						self.movieCount += len(library)

			if self.serverConfig.syncShows.value:
				if section[2] == "showEntry":
					printl(f"show: {section}")
					showUrl = section[3]["contentUrl"]

					if "/all" not in showUrl:
						showUrl += "/all"

					printl(f"showUrl: {showUrl}", self, "D")
					library, mediaContainer = self.plexInstance.getShowsFromSection(showUrl)

					if not dryRun:
						self.syncThrougMediaLibrary(library, myType="Show")
					else:
						self.showCount += len(library)

					for seasons in library:
						if self.cancel:
							break
						printl(f"seasons: {seasons}")

						seasonsUrl = seasons[1]["server"] + seasons[1]["key"]
						printl(f"seasonsUrl: {seasonsUrl}", self, "D")
						library, mediaContainer = self.plexInstance.getSeasonsOfShow(seasonsUrl)

						if not dryRun:
							self.syncThrougMediaLibrary(library, myType="Season")
						else:
							self.seasonCount += len(library)

						for episodes in library:
							if self.cancel:
								break
							printl(f"episode: {episodes}")

							episodesUrl = episodes[1]["server"] + episodes[1]["key"]
							printl(f"episodesUrl: {episodesUrl}", self, "D")
							library, mediaContainer = self.plexInstance.getEpisodesOfSeason(episodesUrl)

							if not dryRun:
								self.syncThrougMediaLibrary(library, myType="Episode")
							else:
								self.episodeCount += len(library)

			if self.serverConfig.syncMusic.value:
				if section[2] == "musicEntry":
					printl("music", self, "D")

					# first we go through the artists
					url = section[3]["contentUrl"]

					if "/all" not in url:
						url += "/all"

					printl(f"url: {url}", self, "D")
					library, mediaContainer = self.plexInstance.getMusicByArtist(url)

					if not dryRun:
						self.syncThrougMediaLibrary(library, myType="Music")
					else:
						self.artistCount += len(library)

					# now we go through the albums
					url = f"{section[3]['contentUrl']}/albums"

					printl(f"url: {url}", self, "D")
					library, mediaContainer = self.plexInstance.getMusicByAlbum(url)

					if not dryRun:
						self.syncThrougMediaLibrary(library, myType="Albums")
					else:
						self.albumCount += len(library)

	def syncThrougMediaLibrary(self, library, myType):
		for media in library:
			if self.cancel:
				break
			printl(f"media: {media}", self, "D")
			self.messages.push((THREAD_WORKING, "\n" + media[1]["title"]))
			self.messagePump.send(0)

			for variant in self.backdropVariants:
				# interupt if needed
				if self.cancel:
					break

				t_height = variant[0]
				t_width = variant[1]
				t_postfix = variant[2]

				# location string
				location = f"{config.plugins.dreamplex.mediafolderpath.value}{self.prefix}_{media[1]['ratingKey']}{t_postfix}"

				# check if backdrop exists
				if fileExists(location):
					msg_text = _("found backdrop - size(%sx%s)") % (t_width, t_height)
					self.messages.push((THREAD_WORKING, msg_text))
					self.messagePump.send(0)
					continue
				else:
					if "art" in media[1] and media[1]["art"] != "":
						msg_text = _("backdrop not found, trying to download ...")
						self.messages.push((THREAD_WORKING, msg_text))
						self.messagePump.send(0)
						#download backdrop
						self.downloadMedia(media[1]["art"], location, t_width, t_height)

			for variant in self.posterVariants:
				# interupt if needed
				if self.cancel:
					break

				t_height = variant[0]
				t_width = variant[1]
				t_postfix = variant[2]

				# location string
				location = f"{config.plugins.dreamplex.mediafolderpath.value}{self.prefix}_{media[1]['ratingKey']}{t_postfix}"

				# check if poster exists
				if fileExists(location):
					msg_text = _("found poster - size(%sx%s)") % (t_width, t_height)
					self.messages.push((THREAD_WORKING, msg_text))
					self.messagePump.send(0)
					continue
				else:
					if "thumb" in media[1] and media[1]["thumb"] != "":
						msg_text = _("poster not found, trying to download ...")
						self.messages.push((THREAD_WORKING, msg_text))
						self.messagePump.send(0)
						self.downloadMedia(media[1]["thumb"], location, t_width, t_height)

			self.decreaseQueueCount(myType=myType)

			msg_text = "\n".join(f"{name}: {count}" for name, count in (
				(_("Movies"), self.movieCount), (_("Shows"), self.showCount), (_("Seasons"), self.seasonCount),
				(_("Episodes"), self.episodeCount), (_("Artists"), self.artistCount), (_("Albums"), self.albumCount)))
			self.progress.push((THREAD_WORKING, msg_text))
			self.progressPump.send(0)

	def decreaseQueueCount(self, myType):
		if myType == "Movie":
			self.movieCount -= 1

		elif myType == "Show":
			self.showCount -= 1

		elif myType == "Season":
			self.seasonCount -= 1

		elif myType == "Episode":
			self.episodeCount -= 1

		elif myType == "Music":
			self.artistCount -= 1

		elif myType == "Albums":
			self.albumCount -= 1

		else:
			raise Exception

	def downloadMedia(self, download_url, location, width, height):
		download_url = download_url.replace('&width=999&height=999', f"&width={width}&height={height}")
		printl(f"download url {download_url}", self, "D")

		errors = []
		downloadToFile(download_url, location, self.getDownloadHeaders(download_url), lambda target, error: errors.append(error), inThread=False)
		if errors[0] is None:
			sleep(0.1)  # leaves the server and the receiver some air
			msg_text = _("... success")
		else:
			msg_text = _("... failed")
		self.messages.push((THREAD_WORKING, msg_text))
		self.messagePump.send(0)

		return True

	def getDownloadHeaders(self, download_url):
		"""Worked out once for each server: with plex.tv each has a token of its own."""
		if self.downloadHeaders is None:
			self.downloadHeaders = {}

		address = urlparse(download_url).netloc
		if address not in self.downloadHeaders:
			headers = {}
			if self.serverConfig.connectionType.value == "2" or self.serverConfig.localAuth.value:
				authHeader = self.plexInstance.get_hTokenForServer(self.plexInstance.getServerFromURL(download_url))
				if authHeader:
					headers["X-Plex-Token"] = authHeader["X-Plex-Token"]
			self.downloadHeaders[address] = headers
		return self.downloadHeaders[address]


THREAD_WORKING = 1
THREAD_FINISHED = 2


class ThreadQueue:
	"""First in, first out: a pump tells of each push, in this order."""

	def __init__(self):
		self.__list = deque()
		self.__lock = Lock()

	def push(self, val):
		with self.__lock:
			self.__list.append(val)

	def pop(self):
		with self.__lock:
			return self.__list.popleft()
