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
from os.path import exists
from pickle import dump, load

from Components.config import config
from Screens.Screen import Screen

from .DP_Memory import libraryMemory
from .DP_View import DP_View
from .DP_ViewFactory import getAllViews
from .DP_Wall import DPS_BannerWall, DPS_CoverWall, DPS_PosterWall, DPS_StageWall
from .DPH_Common import printl2 as printl
from .DPH_Singleton import Singleton


class DP_LibMain(Screen):
	libraryName = ""
	defaultView = None  # the setting for the view it begins with

	def __init__(self, session, initialEntryData):
		self.initialEntryData = initialEntryData
		printl(f"initialEntryData: {self.initialEntryData}", self, "D")

		Screen.__init__(self, session)

		self.views = getAllViews(self.libraryName)
		self.currentViewIndex = int(getattr(config.plugins.dreamplex, self.defaultView).value)
		if self.currentViewIndex >= len(self.views):
			self.currentViewIndex = 0  # another skin with fewer views
		self.defaultViewIndex = self.currentViewIndex

		libraryMemory.openList(self.initialEntryData.get("contentUrl"))
		names = [str(x[0]) for x in self.views]
		if libraryMemory.get("view") in names:
			self.currentViewIndex = names.index(libraryMemory.get("view"))

		DP_View.firstFunctionLevel = DPS_PosterWall.firstFunctionLevel = "1"
		self.onFirstExecBegin.append(self.showView)

	def showView(self):
		x, module, viewParams = self.views[self.currentViewIndex]
		more = viewParams
		if module == "DP_ViewMovies":
			from .DP_ViewMovies import DPS_ViewMovies as view
		elif module == "DP_ViewShows":
			from .DP_ViewShows import DPS_ViewShows as view
		elif module == "DP_ViewMusic":
			from .DP_ViewMusic import DPS_ViewMusic as view
		elif module == "DP_ViewMixed":
			from .DP_ViewMixed import DPS_ViewMixed as view
		else:
			view = {"DP_BannerWall": DPS_BannerWall, "DP_CoverWall": DPS_CoverWall, "DP_StageWall": DPS_StageWall}.get(module, DPS_PosterWall)
			more = self.initialEntryData.get("title")
		self.session.openWithCallback(self.onViewClosed, view, self.libraryName, self.loadLibrary, more)

	def loadLibrary(self, entryData=None, forceUpdate=False):
		return self.loadLibraryData(self.initialEntryData if entryData is None else entryData, forceUpdate)

	def onViewClosed(self, cause=None):
		"""@param cause: a tuple if another view is wanted"""
		printl(f"cause: {cause}", self, "D")

		if cause is not None and cause[0] == DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW:
			self.currentViewIndex = (self.currentViewIndex + 1) % len(self.views)

			# only what differs from the settings, they can still be changed
			libraryMemory.set("view", str(self.views[self.currentViewIndex][0]) if self.currentViewIndex != self.defaultViewIndex else None)
			DP_View.firstFunctionLevel = DPS_PosterWall.firstFunctionLevel = "2"  # so the red key goes on to the next view
			self.showView()
		else:
			self.close()

	def loadLibraryData(self, entryData, forceUpdate):
		url = entryData["contentUrl"]

		uuid = entryData.get("uuid") if "source" in entryData else None
		source = entryData["source"] if uuid is not None else "plex"

		# on this level there is no uuid and nothing says when it was updated: no cache
		if "nextViewMode" in entryData:
			nextViewMode = entryData["nextViewMode"]
			currentViewMode = entryData["currentViewMode"]
			source = "plex"
		else:
			nextViewMode = entryData["type"]
			currentViewMode = None

		# in this case we have to ask plex for sure too
		isWholeSection = str(entryData.get("key")) == "all" or (entryData.get("isSectionRoot", False) and url.endswith("/all"))
		if not isWholeSection:
			source = "plex"

		if forceUpdate:
			source = "plex"

		return self.getLibraryData(source, url, nextViewMode, currentViewMode, uuid, forceUpdate, isWholeSection)

	def getLibraryData(self, source, url, nextViewMode, currentViewMode, uuid, forceUpdate=False, isWholeSection=False):
		if config.plugins.dreamplex.useCache.value and uuid is not None:  # else nothing says when it is out of date
			regeneratePickleFile = False
			self.pickleName = f"{config.plugins.dreamplex.cachefolderpath.value}{uuid}_{nextViewMode}_all.cache"
			pickleFileExists = exists(self.pickleName)

			if source == "cache" and pickleFileExists:
				try:
					library = self.getLibraryDataFromPickle()
					printl("from pickle", self, "D")
				except Exception as e:  # broken, or of another version
					printl(f"cache file can not be read: {e}", self, "W")
					library = self.getLibraryDataFromPlex(url, nextViewMode, currentViewMode)
					regeneratePickleFile = True
			else:
				library = self.getLibraryDataFromPlex(url, nextViewMode, currentViewMode)

				if forceUpdate:
					regeneratePickleFile = True

			# "All" is read from this file: a search or the unwatched are not to be in it
			if isWholeSection and (not pickleFileExists or regeneratePickleFile):
				printl(f"pickleFileExists: {pickleFileExists}", self, "D")
				printl(f"regeneratePickleFile: {regeneratePickleFile}", self, "D")
				self.generateCacheForSection(library)
		else:
			library = self.getLibraryDataFromPlex(url, nextViewMode, currentViewMode)

		return library

	def getLibraryDataFromPickle(self):
		with open(self.pickleName, "rb") as fd:
			return load(fd)

	def getLibraryDataFromPlex(self, url, nextViewMode, currentViewMode):
		printl(f"nextViewMode: {nextViewMode}", self, "D")
		printl(f"currentViewMode: {currentViewMode}", self, "D")
		plexInstance = Singleton().getPlexInstance()
		library = None
		mediaContainer = None

		# MUSIC
		if nextViewMode == "artist":
			library, mediaContainer = plexInstance.getMusicByArtist(url)

		elif nextViewMode == "ShowAlbums" or (currentViewMode == "ShowAlbums" and nextViewMode == "ShowDirectory"):
			library, mediaContainer = plexInstance.getMusicByAlbum(url)

		elif nextViewMode == "ShowTracks":
			library, mediaContainer = plexInstance.getMusicTracks(url)

		# MOVIES
		elif nextViewMode == "movie" or (currentViewMode == "ShowMovies" and nextViewMode == "ShowDirectory"):
			library, mediaContainer = plexInstance.getMoviesFromSection(url)

		elif nextViewMode == "mixed":
			library, mediaContainer = plexInstance.getMixedContentFromSection(url)

		# SHOWS
		elif nextViewMode == "show":
			library, mediaContainer = plexInstance.getShowsFromSection(url)

		elif nextViewMode == "ShowEpisodesDirect":
			library, mediaContainer = plexInstance.getEpisodesOfSeason(url, directMode=True)

		elif nextViewMode == "ShowSeasons":
			library, mediaContainer = plexInstance.getSeasonsOfShow(url)

		elif nextViewMode == "ShowEpisodes":
			library, mediaContainer = plexInstance.getEpisodesOfSeason(url)

		return library, mediaContainer

	def generateCacheForSection(self, library):
		try:
			# up to 2.3.28 the file had no "_all" in its name, and what it held
			# could be a search or the unwatched: it is not read any more
			for name in (self.pickleName, f"{self.pickleName[:-len('_all.cache')]}.cache"):
				if exists(name):
					remove(name)

			# a server that fails gives an empty list too, and the view closes on
			# an empty list before it can be refreshed: ask again the next time
			if library[0]:
				with open(self.pickleName, "wb") as fd:
					dump(library, fd, 2)
		except Exception as e:
			printl(f"Error while saving cache file: {e}", self, "D")
