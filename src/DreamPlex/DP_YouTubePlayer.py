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
from Screens.InfoBar import MoviePlayer


class DPS_YouTubePlayer(MoviePlayer):
	"""The player of the image: a trailer is nothing the server knows. For skinners: it looks like "MoviePlayer"."""

	ENABLE_RESUME_SUPPORT = False

	def __init__(self, session, service):
		MoviePlayer.__init__(self, session, service)
		self.skinName = ["MoviePlayer"]
		self.fromMovieSelection = False  # else openATV keeps the address as the last film that was played

	def leavePlayer(self):
		self.close()

	def leavePlayerOnExit(self):
		if self.shown:
			self.hide()
		else:
			self.close()

	def doEofInternal(self, playing):
		self.close()  # under a menu enigma2 remembers it

	def showMovies(self):
		"""Nothing to choose from here."""
