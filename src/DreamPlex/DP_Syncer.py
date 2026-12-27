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
from glob import glob
from os import remove, replace
from os.path import exists, getsize, join
from shutil import which
from subprocess import PIPE, Popen, run
from threading import Thread
from time import monotonic, sleep

from enigma import ePythonMessagePump

from Components.ActionMap import ActionMap
from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.ScrollLabel import ScrollLabel
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Tools import Notifications

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_NewTitles import newTitles
from .DP_PlexLibrary import PlexLibrary
from .DP_SystemInfo import systemInfo
from .DP_ViewFactory import getGuiElements
from .DP_Wall import pictureFiles
from .DPH_Common import downloadToFile, getSkinResolution, printl2 as printl
from .DPH_ScreenHelper import DPH_PlexScreen, DPH_ScreenHelper
from .DPH_Singleton import Singleton

# what a message of the thread is
THREAD_WORKING = 1
THREAD_PROGRESS = 2
THREAD_FINISHED = 3


class DPS_Syncer(ShowsKeys, Screen, DPH_ScreenHelper, DPH_PlexScreen):
	"""
	Loads the pictures of a whole server (mode "sync"), or makes videos of the
	backdrops that are there (mode "render"). It can go on without this screen.
	"""

	MAX_LINES = 100  # a text that gets longer and longer makes the receiver slow

	footerKeys = ("channel", "exit")

	def __init__(self, session, mode, serverConfig=None):
		Screen.__init__(self, session)
		self.initKeys()
		DPH_ScreenHelper.__init__(self)

		self.guiElements = getGuiElements()

		self.initScreen("syncer")
		self.mode = mode
		self.serverConfig = serverConfig
		self.lineCount = 0

		self["output"] = ScrollLabel()
		self["progress"] = Label()
		self["btn_redText"] = Label(_("Abort"))
		self["btn_red"] = Pixmap()
		self["btn_greenText"] = Label(_("Start Sync") if mode == "sync" else _("Start Rendering"))
		self["btn_green"] = Pixmap()
		self["btn_blueText"] = Label(_("Background"))
		self["btn_blue"] = Pixmap()

		self["setupActions"] = ActionMap(["DPS_Syncer"], {
			"red": self.keyRed,
			"blue": self.keyBlue,
			"green": self.keyGreen,
			"bouquet_up": self["output"].pageUp,
			"bouquet_down": self["output"].pageDown,
			"cancel": self.exit,
		}, -2)

		self.setTitle(_("Server Syncer"))

		# not onShown: that comes again after each message, and wiped the output
		self.onFirstExecBegin.append(self.finishLayout)
		self.onClose.append(self.removeCallbacks)

	def finishLayout(self):
		self.setColorFunctionIcons()

		if self.miniTv:
			self.initMiniTv()

		isRunning = mediaSyncerInfo.isRunning()
		if isRunning and mediaSyncerInfo.mode != self.mode:
			printl(f"busy with another mode: {mediaSyncerInfo.mode}", self, "D")
			if self.mode == "render":
				text = _("Can not start renderer because there is still a syncer running.")
			else:
				text = _("Can not start syncer because there is still a renderer running.")
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO)
			self.close()
			return

		mediaSyncerInfo.setCallbacks(self.showLine, self.showEnd, self["progress"].setText)
		self.updateButtons()

		if isRunning:
			text = _("Reconnecting to background task ...")
		elif self.mode == "render":
			text = _("Please run the media sync in the menu of a server first. It loads the pictures in the size that is needed, %dx%d.") % getVideoSize()
		else:
			text = _("This loads the pictures of all titles of the chosen server, the backdrops in %dx%d too.") % getVideoSize()
		self["output"].setText(f"{text}\n\n")

	def removeCallbacks(self):
		mediaSyncerInfo.setCallbacks(None, None, None)

	def updateButtons(self):
		"""Between the red key and the end of the thread there is nothing to press."""
		isRunning = mediaSyncerInfo.isRunning()
		isActive = isRunning and not mediaSyncerInfo.isCancelled()
		for name, isWanted in (("btn_green", not isRunning), ("btn_red", isActive), ("btn_blue", isActive)):
			for widget in (self[name], self[f"{name}Text"]):
				if isWanted:
					widget.show()
				else:
					widget.hide()

	def keyRed(self):
		if mediaSyncerInfo.isRunning() and not mediaSyncerInfo.isCancelled():
			mediaSyncerInfo.cancel()
			self.showLine(_("Cancelled!"))
			self.updateButtons()

	def keyBlue(self):
		self.close()

	def keyGreen(self):
		if not mediaSyncerInfo.isRunning():
			mediaSyncerInfo.startSyncing(self.mode, self.serverConfig, self.getLibrary() if self.mode == "sync" else None)
			self.updateButtons()

	def getLibrary(self):
		"""The one of the menu this screen was opened from, the settings have none."""
		plexInstance = Singleton().getPlexInstance()
		if not plexInstance or plexInstance.g_serverConfig is not self.serverConfig:
			plexInstance = PlexLibrary(self.serverConfig)
		return plexInstance

	def showLine(self, text):
		self.lineCount += 1
		if self.lineCount > self.MAX_LINES:
			self.lineCount = 0
			self["output"].setText(f"{text}\n")
		else:
			self["output"].appendText(f"{text}\n")

	def showEnd(self):
		self.updateButtons()

	def exit(self):
		if not mediaSyncerInfo.isRunning() or mediaSyncerInfo.isCancelled():
			self.close()
		else:
			self.session.openWithCallback(self.askForBackground, MessageBox, _("Sync or Renderer is still running!\nContinue in background?"), MessageBox.TYPE_YESNO)

	def askForBackground(self, answer):
		if answer:
			self.close()


def getVideoSize():
	"""@return: size of the backdrops videos are made of"""
	return (1280, 720) if getSkinResolution() == "HD" else (1920, 1080)


class MediaSyncerInfo:
	"""Holds what runs in the background, and hands its messages to the screen if there is one."""

	def __init__(self):
		self.thread = None
		self.cancelled = False
		self.mode = None
		self.setCallbacks(None, None, None)

	def setCallbacks(self, onText, onEnd, onProgress):
		self.onText = onText
		self.onEnd = onEnd
		self.onProgress = onProgress

	def startSyncing(self, mode, serverConfig=None, plexInstance=None):
		if not self.isRunning():
			self.mode = mode
			self.cancelled = False
			self.thread = BackgroundMediaSyncer(mode, serverConfig, plexInstance)
			self.thread.messagePump.recv_msg.get().append(self.gotThreadMsg)
			self.thread.start()

	def isRunning(self):
		return self.thread is not None

	def isCancelled(self):
		return self.cancelled

	def cancel(self):
		# it runs until the thread says so: a second one started meanwhile got the messages of the first
		if self.thread is not None:
			self.cancelled = self.thread.cancel = True

	def gotThreadMsg(self, msg):
		"""The pump hands a message over, it is not used: the text waits in the queue."""
		kind, text = self.thread.messages.popleft()
		callback = self.onProgress if kind == THREAD_PROGRESS else self.onText
		if callback is not None:
			callback(text)

		if kind == THREAD_FINISHED:
			self.thread.messagePump.recv_msg.get().remove(self.gotThreadMsg)
			self.thread = None  # with the list of all titles
			self.tellEnd()

	def tellEnd(self):
		if self.onEnd is not None:
			self.onEnd()

		if self.isCancelled():
			printl("aborted, nothing to announce", self, "D")
		else:
			text = _("DreamPlex: Rendering finished!\n") if self.mode == "render" else _("DreamPlex: Mediasync finished!\n")
			Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO, timeout=0)


mediaSyncerInfo = MediaSyncerInfo()


class BackgroundMediaSyncer(Thread):

	PICTURE_KEYS = "ratingKey", "type", "title", "server", "thumb", "art", "parentThumb", "banner"
	PROGRESS_PAUSE = 0.3  # seconds, titles with nothing to load go by faster than anybody can read
	MAX_FAILURES = 5  # in a row: the disk is full, or the programs do not work

	def __init__(self, mode, serverConfig=None, plexInstance=None):
		Thread.__init__(self, daemon=True)  # enigma2 would wait for it at its end
		self.mode = mode
		self.serverConfig = serverConfig
		self.plexInstance = plexInstance
		self.cancel = False
		self.messages = deque()
		self.messagePump = ePythonMessagePump()  # tells of each message, in this order
		self.downloadHeaders = {}
		self.lastProgress = 0

	def tell(self, text, kind=THREAD_WORKING):
		self.messages.append((kind, text))
		self.messagePump.send(0)

	def tellProgress(self, text, isLast=False):
		if isLast or monotonic() - self.lastProgress >= self.PROGRESS_PAUSE:
			self.lastProgress = monotonic()
			self.tell(text, THREAD_PROGRESS)

	def run(self):
		try:
			text = self.renderBackdrops() if self.mode == "render" else self.syncMedia()
		except Exception as e:
			printl(f"the run ended: {e!r}", self, "E")
			text = _("Error!\nError-message:%s\nPress Exit to close.") % e
		self.tell(_("Process aborted.\nPress Exit to close.") if self.cancel else text, THREAD_FINISHED)

	def renderBackdrops(self):
		"""@return: how it went"""
		missing = systemInfo.getMissingVideoTools()
		if missing:
			return _("The videos can not be made, these programs are missing: %s\n\nSystem > System check installs the package %s.\nPress Exit to close.") % (", ".join(missing), "mjpegtools")

		width, height = getVideoSize()
		folder = config.plugins.dreamplex.mediafolderpath.value
		names = sorted(glob(f"*_backdrop_{width}x{height}_v2.jpg", root_dir=folder))
		self.tell(_("Backdrops with %dx%d: %d") % (width, height, len(names)))

		made = failed = failures = 0
		for index, name in enumerate(names, 1):
			if self.cancel or failures == self.MAX_FAILURES:
				break
			self.tellProgress(_("Backdrop %d of %d") % (index, len(names)), isLast=index == len(names))
			source = join(folder, name)
			target = f"{source.removesuffix('.jpg')}.m1v"
			if not exists(target):
				try:
					self.renderVideo(source, target, width, height)
					made += 1
					failures = 0
				except Exception as e:  # one damaged picture is no reason to leave the others out
					printl(f"no video of {source}: {e!r}", self, "W")
					self.tell(f"{name}: {e}")
					failed += 1
					failures += 1
		return _("Finished: %d new videos, %d failed.") % (made, failed)

	def renderVideo(self, source, target, width, height):
		"""Raises an error with the reason if there is no video at the end."""
		from PIL import Image  # most users never make videos

		picture, video = f"{target}.part.jpg", f"{target}.part"
		try:
			# the programs know neither each kind of jpeg nor each size
			with Image.open(source) as image:
				image.convert("RGB").resize([(x + 15) // 16 * 16 for x in image.size]).save(picture, "JPEG", quality=95, subsampling=2)

			reader = which("jpeg2yuv"), "-v", "0", "-f", "25", "-n1", "-I", "p", "-j", picture
			writer = which("mpeg2enc"), "-v", "0", "-f", "12", "-x", str(width), "-y", str(height), "-a", "3", "-4", "1", "-2", "1", "-q", "1", "-H", "--level", "high", "-o", video
			with Popen(reader, stdout=PIPE, stderr=PIPE) as frames:
				result = run(writer, stdin=frames.stdout, capture_output=True)
				frames.stdout.close()  # or it waits for a reader that has given up
				problem = frames.stderr.read() + result.stderr
			if frames.returncode or result.returncode or not exists(video) or not getsize(video):
				raise RuntimeError(problem.decode("utf-8", "replace").strip() or _("There is no video at the end."))
			replace(video, target)
		finally:
			for name in (picture, video):
				if exists(name):
					remove(name)

	def getSizes(self):
		"""@return: set of (kind, width, height), all that the lists and the walls want"""
		sizes = {("backdrop", *getVideoSize())}  # for the miniTv, and to make videos of them
		return sizes.union(*(newTitles.getSizes(x) for x in ("movies", "mixed", "shows", "music")))

	def syncMedia(self):
		"""@return: how it went"""
		sections = self.getSections()
		if not sections and not self.cancel:
			# nothing was read, so nothing is done: say why
			raise RuntimeError(self.plexInstance.getLastErrorMessage())

		self.tell(_("Fetching complete library data. This could take a while ..."))
		titles = []
		counts = {}  # kind of titles: how many are left
		for name, entries in self.readLibraries(sections):
			counts[name] = counts.get(name, 0) + len(entries)
			titles += [(name, {x: entry[1][x] for x in self.PICTURE_KEYS if x in entry[1]}) for entry in entries]
			self.tellProgress(self.getCountText(counts))

		sizes = sorted(self.getSizes())
		loaded = failed = 0
		for name, data in titles:
			if self.cancel:
				break
			new, bad = self.syncTitle(data, sizes)
			loaded += new
			failed += bad
			counts[name] -= 1
			self.tellProgress(self.getCountText(counts), isLast=data is titles[-1][1])
		return _("Finished: %d new pictures, %d failed.") % (loaded, failed)

	def getCountText(self, counts):
		return "\n".join(f"{name}: {count}" for name, count in counts.items())

	def getSections(self):
		"""With 'Summarize Servers' plex.tv gives a list of the servers first."""
		sections = []
		for section in self.plexInstance.getAllSections():
			if section[2] == "serverFilter":
				sections += self.plexInstance.getAllSections(serverFilterActive=section[3]["serverName"])
			else:
				sections.append(section)
		return sections

	def readLibraries(self, sections):
		"""@return: generator of (kind of the titles, list of them)"""
		plex, wanted = self.plexInstance, self.serverConfig
		for section in sections:
			kind = section[2]
			if self.cancel:
				break

			if kind == "movieEntry" and wanted.syncMovies.value:
				yield _("Movies"), plex.getMoviesFromSection(self.getAddress(section, "all"))[0]

			elif kind == "showEntry" and wanted.syncShows.value:
				shows = plex.getShowsFromSection(self.getAddress(section, "all"))[0]
				yield _("Shows"), shows
				for show in shows:
					if self.cancel:
						break
					seasons = plex.getSeasonsOfShow(plex.getContentUrl(show[1]["server"], show[1]["key"]))[0]
					yield _("Seasons"), seasons
					for season in seasons:
						if self.cancel:
							break
						yield _("Episodes"), plex.getEpisodesOfSeason(plex.getContentUrl(season[1]["server"], season[1]["key"]))[0]

			elif kind == "musicEntry" and wanted.syncMusic.value:
				yield _("Artists"), plex.getMusicByArtist(self.getAddress(section, "all"))[0]
				yield _("Albums"), plex.getMusicByAlbum(self.getAddress(section, "albums"))[0]

	def getAddress(self, section, name):
		return f"{section[3]['contentUrl'].removesuffix('/all')}/{name}"

	def syncTitle(self, data, sizes):
		"""@return: number of new pictures, number of those that did not come"""
		new = bad = 0
		for kind, width, height in sizes:
			url = pictureFiles.getUrl(data, kind, width, height)
			target = pictureFiles.getFile(self.plexInstance, data, kind, width, height)
			if url and not self.cancel and not exists(target):
				if self.downloadMedia(url, target):
					new += 1
				else:
					bad += 1
		if bad:
			self.tell(_("%s: %d new pictures, %d failed") % (data.get("title", ""), new, bad))
		elif new:
			self.tell(_("%s: %d new pictures") % (data.get("title", ""), new))
		return new, bad

	def downloadMedia(self, url, target):
		"""@return: whether it is there now"""
		errors = []
		downloadToFile(url, target, self.getDownloadHeaders(url), lambda name, error: errors.append(error), inThread=False)
		isLoaded = errors == [None]
		if isLoaded:
			sleep(0.1)  # leaves the server and the receiver some air
		return isLoaded

	def getDownloadHeaders(self, url):
		"""Worked out once for each server: with plex.tv each has a token of its own."""
		address = self.plexInstance.getServerFromURL(url)
		if address not in self.downloadHeaders:
			isNeeded = self.serverConfig.connectionType.value == "2" or self.serverConfig.localAuth.value
			self.downloadHeaders[address] = (self.plexInstance.get_hTokenForServer(address) if isNeeded else None) or {}
		return self.downloadHeaders[address]
