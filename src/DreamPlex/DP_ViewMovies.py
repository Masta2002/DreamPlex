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
from .DP_View import DP_View

from . import _  # _ is translation


class DPS_ViewMovies(DP_View):
	def __init__(self, viewClass, libraryName, loadLibraryFnc, viewParams):
		DP_View.__init__(self, viewClass, libraryName, loadLibraryFnc, viewParams)

		self.setTitle(_("Movies"))

	def _refresh(self):
		# we use this for filtermode at startup
		self.filterableContent = True

		# handle pictures
		self.changeBackdrop = True
		self.changePoster = True

		self.pname = self.bname = self.details.get("ratingKey", "temp")

		# handle content
		self["title"].setText(self.details.get("title", " "))
		self["tag"].setText(self.details.get("tagline", " "))
		self["shortDescription"].setText(self.details.get("summary", " "))
		self["cast"].setText(self.details.get("cast", " "))
		self["writer"].setText(self.details.get("writer", " "))
		self["director"].setText(self.details.get("director", " "))
		self["studio"].setText(self.details.get("studio", " "))
		self["genre"].setText(self.details.get("genre", " - "))
		self["year"].setText(str(self.details.get("year", " - ")))

		self.setTechnicalDetails()

		if not self.fastScroll or self.showMedia:
			# handle all pixmaps
			self.handlePopularityPixmaps()
			self.handleCodecPixmaps()
			self.handleAspectPixmaps()
			self.handleResolutionPixmaps()
			self.handleRatedPixmaps()
			self.handleSoundPixmaps()
			self.handleSoundChannelsPixmaps()

		# final sets
		self.setDuration()
		self.setMediaFunctions()

		# now gather information for pictures
		self.getPictureInformationToLoad()

	def onLeave(self):
		super().onLeave()

		if self.viewStep >= 0:  # else the screen is closed
			self.refresh()
