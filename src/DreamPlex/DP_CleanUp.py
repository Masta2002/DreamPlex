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
from os import listdir, remove
from os.path import basename, getsize, join

from Components.config import config
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox

from . import _
from .DPH_Common import convertSize, printl2 as printl, runInThread


class StoredFiles:
	"""
	What DreamPlex has loaded and can load again. Only names it gives itself
	count: the folders are chosen by the user and may hold other things.
	"""

	POSTERS, BANNERS, BACKDROPS, VIDEOS, LISTS = "posters", "banners", "backdrops", "videos", "lists"

	def __init__(self, mediaFolder, cacheFolder):
		self.mediaFolder = mediaFolder
		self.cacheFolder = cacheFolder

	def getKind(self, name):
		kind = None
		if name.endswith("_v2.jpg") and "_poster_" in name:
			kind = self.POSTERS
		elif name.endswith("_v2.jpg") and "_banner_" in name:
			kind = self.BANNERS
		elif name.endswith("_v2.jpg") and "_backdrop_" in name:
			kind = self.BACKDROPS
		elif name.endswith("_v2.m1v") and "_backdrop_" in name:
			kind = self.VIDEOS
		return kind

	def getFiles(self):
		"""@return: dict of kind: list of (path, size)"""
		files = {self.POSTERS: [], self.BANNERS: [], self.BACKDROPS: [], self.VIDEOS: [], self.LISTS: []}
		for folder, isMedia in ((self.mediaFolder, True), (self.cacheFolder, False)):
			try:
				names = listdir(folder)
			except OSError:  # not there yet
				names = []
			for name in names:
				kind = self.getKind(name) if isMedia else self.LISTS if name.endswith(".cache") else None
				if kind is not None:
					try:
						files[kind].append((join(folder, name), getsize(join(folder, name))))
					except OSError:  # gone meanwhile
						pass
		return files

	def forgetTitles(self, prefix, ratingKeys):
		"""
		The pictures of these titles, they are loaded again when they are shown.

		@param prefix: name of the server, as the files begin with it
		"""
		starts = tuple(f"{prefix}_{x}_{kind}_" for x in ratingKeys for kind in ("poster", "banner", "backdrop"))
		files = self.getFiles()
		return self.delete([x for kind in (self.POSTERS, self.BANNERS, self.BACKDROPS) for x in files[kind] if basename(x[0]).startswith(starts)])

	def delete(self, files):
		"""@return: how many could not be deleted"""
		failed = 0
		for path, x in files:
			try:
				remove(path)
			except FileNotFoundError:
				pass
			except OSError as e:
				printl(f"{path}: {e}", self, "W")
				failed += 1
		return failed


class CleanUp:
	"""Asks what is to be deleted and does it in the background."""

	def __init__(self, screen):
		self.screen = screen
		self.session = screen.session
		self.storedFiles = StoredFiles(config.plugins.dreamplex.mediafolderpath.value, config.plugins.dreamplex.cachefolderpath.value)

	def start(self):
		runInThread(self.storedFiles.getFiles, self.onFiles, screen=self.screen)

	def onFiles(self, files, error):
		names = ((StoredFiles.POSTERS, _("Posters")), (StoredFiles.BANNERS, _("Banners")), (StoredFiles.BACKDROPS, _("Backdrops")), (StoredFiles.VIDEOS, _("Backdrop videos")), (StoredFiles.LISTS, _("Lists of the libraries")))
		choices = [(f"{name}: {len(files[kind])}, {convertSize(sum(x[1] for x in files[kind]))}", files[kind]) for kind, name in names if files and files[kind]]
		if choices:
			self.session.openWithCallback(self.onChoice, ChoiceBox, title=f"{_('Delete stored pictures')}\n\n{_('What do you want to delete? It is loaded again when it is needed.')}", list=choices)
		else:
			self.session.open(MessageBox, _("There is nothing to delete."), MessageBox.TYPE_INFO, timeout=5)

	def onChoice(self, choice):
		if choice:
			runInThread(lambda: self.storedFiles.delete(choice[1]), self.onDeleted, screen=self.screen)

	def onDeleted(self, failed, error):
		if failed or error:
			self.session.open(MessageBox, _("Not all files could be deleted."), MessageBox.TYPE_ERROR)
		else:
			self.start()
