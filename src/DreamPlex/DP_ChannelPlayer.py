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
from enigma import eServiceReference

from Components.ActionMap import ActionMap

from .DP_Players import players
from .DP_YouTubePlayer import DPS_YouTubePlayer


class DPS_ChannelPlayer(DPS_YouTubePlayer):
	"""A TV channel of Plex: channel up and down for the next ones of the list. For skinners: it looks like "MoviePlayer"."""

	def __init__(self, session, channels, rows, index):
		self.channels = channels
		self.rows = rows
		self.index = index
		DPS_YouTubePlayer.__init__(self, session, self.getService())
		self["channelActions"] = ActionMap(["DP_View"], {
			"levelNext": lambda: self.zap(1),
			"levelPrevious": lambda: self.zap(-1)
		}, -3)

	def getService(self):
		number = players.getServiceId()
		service = eServiceReference(number, 0, self.channels.getUrl(self.rows[self.index]))
		service.setName(self.rows[self.index]["name"])
		return service

	def zap(self, step):
		self.index = (self.index + step) % len(self.rows)
		self.session.nav.playService(self.getService())
		self.doShow()

	def close(self, *result):
		DPS_YouTubePlayer.close(self, self.index)
