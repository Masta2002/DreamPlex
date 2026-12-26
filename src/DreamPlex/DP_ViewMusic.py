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


class DPS_ViewMusic(DP_View):

	fromDirectory = False  # the tracks of a folder, not of an album

	def __init__(self, viewClass, libraryName, loadLibraryFnc, viewParams):
		DP_View.__init__(self, viewClass, libraryName, loadLibraryFnc, viewParams)

		self.setTitle(_("Music"))

	def _refresh(self):
		# we use this for filtermode at startup
		self.filterableContent = True

		self.setMediaFunctions()

		kind = self.details["type"]
		self.changePoster = self.changeBackdrop = kind in ("album", "artist")
		self.resetPoster = self.resetBackdrop = kind != "track"
		self.pname = self.bname = "temp"

		if kind in ("album", "artist"):
			self["title"].setText(self.details.get("title", " "))
			self["shortDescription"].setText(self.details.get("summary", " "))
			if kind == "album":
				self["leafCount"].setText(self.details.get("leafCount", " "))
				self["year"].setText(str(self.details.get("year", " - ")))
				self.toggleElementVisibilityWithLabel("year")
			else:
				self["genre"].setText(self.details.get("genre", " - "))

			self.toggleElementVisibilityWithLabel("genre")
			self["shortDescription"].show()

			self.hideMediaPixmaps()
			if self.tagType != self.lastTagType:
				self.hideMediaFunctions()

			self.pname = self.bname = self.details.get("ratingKey") or self.details.get("parentRatingKey", "temp")

		elif kind == "track":
			self.setDuration()
			self.setTechnicalDetails()

			# in an album the picture is there already
			if self.fromDirectory and "parentRatingKey" in self.details:
				self.pname = self.bname = self.details["parentRatingKey"]
				self.changePoster = self.changeBackdrop = True

		# now gather information for pictures
		self.getPictureInformationToLoad()

	def onLeave(self):
		# first we have to turn off filtermode or the keypress that is needed to refresh function names will be interpreted as filter action
		self.toggleFilterMode(quit=True)

		super().onLeave()

		if self.viewStep >= 0:  # else the screen is closed
			self.restoreElementsInViewStep()
			self.refresh()

			if self.startWithFilterMode:
				self.onKey4()

	def onEnter(self):
		# first we have to turn off filtermode or the keypress that is needed to refresh function names will be interpreted as filter action
		self.toggleFilterMode(quit=True)

		self.fromDirectory = self.isFolder
		super().onEnter()
