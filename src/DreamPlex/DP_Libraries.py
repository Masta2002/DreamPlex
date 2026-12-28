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


class Libraries:
	"""Finds the library that belongs to the kind of a server."""

	NAMES = {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby"}

	def create(self, serverConfig):
		if serverConfig.serverKind.value == "plex":
			from .DP_PlexLibrary import PlexLibrary as library  # only the one that is used
		else:
			from .DP_MediaBrowserLibrary import MediaBrowserLibrary as library
		return library(serverConfig)


libraries = Libraries()
