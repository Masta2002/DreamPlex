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
from os.path import exists
from subprocess import run, TimeoutExpired

from enigma import eServiceReference

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox

from . import _
from .DP_Players import players
from .DPH_Common import durationToTime, printl2 as printl, runInThread


class YouTube:
	"""
	Trailers of YouTube, found and opened by the program yt-dlp. search() and
	getUrl() take many seconds on a receiver: they belong in a thread.
	"""

	PROGRAM = "/usr/bin/yt-dlp"
	PACKAGE = "python3-yt-dlp"
	RESULTS = 10
	TIMEOUT = 150  # a slow receiver needs one and a half minutes for the scripts of YouTube
	# H.264 and 1080p with up to 30 pictures, because older receivers can do no more; picture and sound in one is only 360p
	FORMAT = "(bv[height<=1080][height>720][fps<=30][vcodec^=avc1][protocol^=http]/bv[height<=720][vcodec^=avc1][protocol^=http])+ba[acodec^=mp4a][audio_channels<=2]/best[acodec!=none]"

	FAST = "youtube:player_client=visionos"  # needs no script of YouTube to be run, that takes a minute and more on a receiver

	def isInstalled(self):
		return exists(self.PROGRAM)

	def ask(self, *arguments):
		"""@return: what the program writes, raises RuntimeError with its last line if it fails"""
		try:
			answer = run((self.PROGRAM, "--no-warnings", "--no-playlist", "--socket-timeout", "15", "--js-runtimes", "quickjs", *arguments), capture_output=True, timeout=self.TIMEOUT, check=False)
		except TimeoutExpired:
			raise RuntimeError(_("YouTube does not answer.")) from None
		if answer.returncode:
			lines = answer.stderr.decode("utf-8", "replace").strip().splitlines()
			raise RuntimeError(lines[-1] if lines else f"yt-dlp: {answer.returncode}")
		return answer.stdout.decode("utf-8", "replace")

	def search(self, words):
		"""@return: list of (text for the choice, id of the video)"""
		videos = loads(self.ask("--flat-playlist", "-J", f"ytsearch{self.RESULTS}:{words}")).get("entries") or []
		return [(self.getText(x), x["id"]) for x in videos if x.get("id") and x.get("live_status") not in ("is_live", "is_upcoming")]

	def getText(self, video):
		duration = durationToTime(int(video.get("duration") or 0) * 1000) if video.get("duration") else ""
		return "  -  ".join(x for x in (video.get("title") or video["id"], video.get("channel") or "", duration) if x)

	def getUrl(self, videoId):
		"""@return: what a player is given, the sound behind the picture if they are two streams"""
		# the addresses are only good for the IP that asked for them, and the players go over IPv4 where there are both
		words = "--force-ipv4", "-f", self.FORMAT, "-g", f"https://www.youtube.com/watch?v={videoId}"
		try:
			lines = self.ask("--extractor-args", self.FAST, *words).split()
		except RuntimeError as error:
			printl(f"the fast way does not work: {error}", self, "W")
			lines = self.ask(*words).split()
		if not lines:
			raise RuntimeError(_("YouTube does not answer."))
		return "&suburi=".join(lines[:2])


youTube = YouTube()


class YouTubeTrailer:
	"""Searches the trailer of a title, lets choose one and plays it."""

	def __init__(self, session, onPlay=None):
		"""@param onPlay: called right before the player opens, it needs the decoder"""
		self.session = session
		self.onPlay = onPlay
		self.screen = None  # the message while it is busy

	def open(self, data):
		"""@param data: of the title, as the server sent it"""
		if youTube.isInstalled():
			words = self.getWords(data)
			self.wait(_("Searching on YouTube: %s") % words, lambda: youTube.search(words), self.onFound)
		else:
			self.session.open(MessageBox, _("Trailers of YouTube need the package %s. System check installs it from the feed.") % youTube.PACKAGE, MessageBox.TYPE_INFO)

	def getWords(self, data):
		"""A season and an episode say little without their show."""
		name = {"episode": "grandparentTitle", "season": "parentTitle"}.get(data.get("type"), "title")
		year = data.get("year", "") if name == "title" else ""
		# TRANSLATORS: what is searched on YouTube, add the language if that finds better ones
		return _("%s trailer") % f"{data.get(name) or data.get('title', '')} {year}".strip()

	def wait(self, text, work, onDone):
		"""The answer comes as the answer of the message; leaving the message calls it off."""

		def onAnswer(result, error):
			screen.close((result, error))  # something may lie over it, then it closes when it is on top again

		def onClosed(answer=None):
			if isinstance(answer, tuple):
				result, error = answer
				if error is not None or not result:
					printl(f"YouTube: {error}", "DP_YouTube::wait", "W")
					self.session.open(MessageBox, str(error) if error is not None else _("There is nothing here."), MessageBox.TYPE_INFO)
				else:
					onDone(result)

		self.screen = screen = self.session.openWithCallback(onClosed, MessageBox, text, MessageBox.TYPE_INFO)
		runInThread(work, onAnswer, screen=self.screen)

	def onFound(self, videos):
		self.session.openWithCallback(self.onChosen, ChoiceBox, title=_("Select media to play"), list=videos)

	def onChosen(self, choice=None):
		if choice:
			self.wait(_("Loading..."), lambda: youTube.getUrl(choice[1]), lambda url: self.play(choice[0], url))

	def play(self, name, url):
		from .DP_YouTubePlayer import DPS_YouTubePlayer  # loads the whole info bar of enigma2, so only when something is played
		number = players.getServiceId()
		# gstplayer does not know the second address
		service = eServiceReference(number if number == players.EXTEPLAYER3 else players.DEFAULT, 0, url)
		service.setName(name)
		if self.onPlay is not None:
			self.onPlay()
		self.session.open(DPS_YouTubePlayer, service)
