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

import pickle
from Screens.Screen import Screen

from Components.config import config

from .DP_ViewFactory import getAllViews
from .DP_View import DP_View

from .DP_Memory import libraryMemory

from .DPH_Singleton import Singleton

from .__common__ import printl2 as printl

#===============================================================================
#
#===============================================================================


class DP_LibMain(Screen):

	#===========================================================================
	#
	#===========================================================================
	def __init__(self, session, libraryName):
		printl("", self, "S")
		printl(f"libraryName: {libraryName}", self, "D")

		Screen.__init__(self, session)
		self._libraryName = libraryName

		self._views = getAllViews(libraryName)

		if self._libraryName == "movies":
			self.currentViewIndex = int(config.plugins.dreamplex.defaultMovieView.value)

		elif self._libraryName == "shows":
			self.currentViewIndex = int(config.plugins.dreamplex.defaultShowView.value)

		elif self._libraryName == "music":
			self.currentViewIndex = int(config.plugins.dreamplex.defaultMusicView.value)

		else:
			self.currentViewIndex = int(config.plugins.dreamplex.defaultMixedView.value)

		if self.currentViewIndex >= len(self._views):
			self.currentViewIndex = 0  # another skin with fewer views
		self.defaultViewIndex = self.currentViewIndex

		libraryMemory.openList(self.initalEntryData.get("contentUrl"))
		names = [str(x[0]) for x in self._views]
		if libraryMemory.get("view") in names:
			self.currentViewIndex = names.index(libraryMemory.get("view"))

		self.onFirstExecBegin.append(self.showView)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showView(self):
		printl("", self, "S")

		viewParams = self._views[self.currentViewIndex][2]
		modulename = self._views[self.currentViewIndex][1]
		if modulename == 'DP_ViewMovies':
			from .DP_ViewMovies import DPS_ViewMovies
			self.session.openWithCallback(self.onViewClosed, DPS_ViewMovies, self._libraryName, self.loadLibrary, viewParams)
		elif modulename in ('DP_Wall', 'DP_BannerWall'):
			from .DP_Wall import DPS_BannerWall, DPS_PosterWall
			self.session.openWithCallback(self.onViewClosed, DPS_PosterWall if modulename == 'DP_Wall' else DPS_BannerWall, self._libraryName, self.loadLibrary, self.initalEntryData.get("title"))
		elif modulename == 'DP_ViewShows':
			from .DP_ViewShows import DPS_ViewShows
			self.session.openWithCallback(self.onViewClosed, DPS_ViewShows, self._libraryName, self.loadLibrary, viewParams)
		elif modulename == 'DP_ViewMusic':
			from .DP_ViewMusic import DPS_ViewMusic
			self.session.openWithCallback(self.onViewClosed, DPS_ViewMusic, self._libraryName, self.loadLibrary, viewParams)
		elif modulename == 'DP_ViewMixed':
			from .DP_ViewMixed import DPS_ViewMixed
			self.session.openWithCallback(self.onViewClosed, DPS_ViewMixed, self._libraryName, self.loadLibrary, viewParams)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def loadLibrary(self):
		printl("", self, "S")

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onViewClosed(self, cause=None):
		"""
		Called if View has closed, react on cause for example change to different view
		"""
		printl("", self, "S")
		printl(f"cause: {cause}", self, "D")

		if cause is not None:
			if cause[0] == DP_View.ON_CLOSED_CAUSE_SAVE_DEFAULT:
				self.close()

			elif cause[0] == DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW or cause[0] == DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW_FORCE_UPDATE:
				self.currentViewIndex += 1
				if len(self._views) <= self.currentViewIndex:
					self.currentViewIndex = 0

				if len(cause) >= 5 and cause[4] is not None:
					for i in range(len(self._views)):
						if cause[4] == self._views[i][1]:
							self.currentViewIndex = i
							break

				# only what differs from the settings, they can still be changed
				libraryMemory.set("view", str(self._views[self.currentViewIndex][0]) if self.currentViewIndex != self.defaultViewIndex else None)
				self.showView()

			else:
				printl("", self, "C")
				self.close()

		else:
			printl("", self, "C")
			self.close()

	#===========================================================================
	#
	#===========================================================================
	def loadLibraryData(self, entryData, forceUpdate):
		printl("", self, "S")

		url = entryData["contentUrl"]

		if "source" in entryData:
			try:
				source = entryData["source"]
				uuid = entryData["uuid"]
			except Exception:
				source = "plex"
				uuid = None
		else:
			source = "plex"
			uuid = None

		# in this case we do not use cache because there is no uuid and updated on information on this level
		# maybe we find a way later and implement it than
		if "nextViewMode" in entryData:
			nextViewMode = entryData["nextViewMode"]
			currentViewMode = entryData["currentViewMode"]
			source = "plex"
		else:
			nextViewMode = entryData["type"]
			currentViewMode = None

		# in this case we have to ask plex for sure too
		isWholeSection = str(entryData.get('key')) == "all"
		if not isWholeSection:
			source = "plex"

		if forceUpdate:
			source = "plex"

		library, mediaContainer = self.getLibraryData(source, url, nextViewMode, currentViewMode, uuid, forceUpdate, isWholeSection)

		printl("", self, "C")
		return library, mediaContainer

	#===========================================================================
	#
	#===========================================================================
	def getLibraryData(self, source, url, nextViewMode, currentViewMode, uuid, forceUpdate=False, isWholeSection=False):
		printl("", self, "S")

		if config.plugins.dreamplex.useCache.value:
			pickleFileExists = False
			regeneratePickleFile = False
			#noinspection PyAttributeOutsideInit
			self.pickleName = f"{config.plugins.dreamplex.cachefolderpath.value}{uuid}_{nextViewMode}_all.cache"
			if os.path.exists(self.pickleName):
				pickleFileExists = True

			# params['cache'] is default None. if it is present and it is False we know that we triggered refresh
			# for this reason we have to set self.g_source = 'plex' because the if is with "or" and not with "and" which si not possible
			if source == "cache" and pickleFileExists:
				try:
					library = self.getLibraryDataFromPickle()
					printl("from pickle", self, "D")
				except Exception:
					printl("cache file not found", self, "D")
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

		printl("", self, "C")
		return library

	#===========================================================================
	#
	#===========================================================================
	def getLibraryDataFromPickle(self):
		printl("", self, "S")

		fd = open(self.pickleName, "rb")
		pickleData = pickle.load(fd)
		fd.close()

		printl("", self, "C")
		return pickleData

	#===========================================================================
	#
	#===========================================================================
	def getLibraryDataFromPlex(self, url, nextViewMode, currentViewMode):
		printl("", self, "S")

		printl(f"nextViewMode: {nextViewMode}", self, "D")
		printl(f"currentViewMode: {currentViewMode}", self, "D")
		library = None
		mediaContainer = None

		# MUSIC
		if nextViewMode == "artist":
			library, mediaContainer = Singleton().getPlexInstance().getMusicByArtist(url)

		elif nextViewMode == "ShowAlbums" or (currentViewMode == "ShowAlbums" and nextViewMode == "ShowDirectory"):
			library, mediaContainer = Singleton().getPlexInstance().getMusicByAlbum(url)

		elif nextViewMode == "ShowTracks":
			library, mediaContainer = Singleton().getPlexInstance().getMusicTracks(url)

		# MOVIES
		elif nextViewMode == "movie" or (currentViewMode == "ShowMovies" and nextViewMode == "ShowDirectory"):
			library, mediaContainer = Singleton().getPlexInstance().getMoviesFromSection(url)

		elif nextViewMode == "mixed":
			library, mediaContainer = Singleton().getPlexInstance().getMixedContentFromSection(url)

		# SHOWS
		elif nextViewMode == "show":
			library, mediaContainer = Singleton().getPlexInstance().getShowsFromSection(url)

		elif nextViewMode == "ShowEpisodesDirect":
			library, mediaContainer = Singleton().getPlexInstance().getEpisodesOfSeason(url, directMode=True)

		elif nextViewMode == "ShowSeasons":
			library, mediaContainer = Singleton().getPlexInstance().getSeasonsOfShow(url)

		elif nextViewMode == "ShowEpisodes":
			library, mediaContainer = Singleton().getPlexInstance().getEpisodesOfSeason(url)

		printl("", self, "C")
		return library, mediaContainer

	#===========================================================================
	#
	#===========================================================================
	def generateCacheForSection(self, library):
		printl("", self, "S")

		try:
			# up to 2.3.28 the file had no "_all" in its name, and what it held
			# could be a search or the unwatched: it is not read any more
			for name in (self.pickleName, f"{self.pickleName[:-len('_all.cache')]}.cache"):
				if os.path.exists(name):
					os.remove(name)

			# a server that fails gives an empty list too, and the view closes on
			# an empty list before it can be refreshed: ask again the next time
			if library[0]:
				fd = open(self.pickleName, "wb")
				pickle.dump(library, fd, 2)  # pickle.HIGHEST_PROTOCOL
				fd.close()
		except Exception as e:
			printl(f"Error while saving cache file: {e}", self, "D")

		printl("", self, "C")
