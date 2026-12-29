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
from urllib.parse import quote, unquote

from . import _


class MediaBrowserExtras:
	"""
	What PlexExtras is for Plex: the requests that go beyond the lists of a
	library. What Plex has as the watchlist of the account are the favourites
	of the user here. All of them wait for an answer: never on the main loop.
	"""

	# one request each: the servers also find what is only similar, and many films left no room for the show that was wanted
	SEARCHED = ("Movie,Video,MusicVideo", "Series", "Episode", "BoxSet,MusicArtist,MusicAlbum", "Audio")
	CAN_RATE = False  # there are no stars, only the favourites

	def __init__(self, library):
		self.library = library

	def getListTexts(self):
		"""@return: name of the list, entry of the menu, what is shown after putting a title on it and taking it off"""
		return _("Favourites"), _("Favourites: put on it or take off"), _("It is one of the favourites now."), _("It is not one of the favourites any more.")

	def search(self, server, text):
		"""In all libraries at once."""
		library = self.library
		if not library.userId:
			library.signIn()
		rows = [y for x in self.SEARCHED for y in library.getMixedContentFromSection(library.getItemsUrl(SearchTerm=unquote(text), Recursive="true", IncludeItemTypes=x, Fields=library.LIST_FIELDS, Limit=30))[0]]
		if not rows:
			library.lastError = library.lastError or _("Nothing was found.")
		return rows, {}

	def getPeople(self, server, ratingKey):
		"""@return: list of (name, role or "", "actor" or "director", id)"""
		people = self.library.getItem(ratingKey).get("People") or []
		return [(x.get("Name"), x.get("Role") or "", name, x.get("Id")) for kind, name in (("Director", "director"), ("Actor", "actor")) for x in people if x.get("Type") == kind and x.get("Name") and x.get("Id")]

	def getTitlesOf(self, server, kind, number):
		library = self.library
		return library.getMixedContentFromSection(library.getItemsUrl(PersonIds=number, Recursive="true", IncludeItemTypes="Movie,Series,Video", SortBy="SortName", Fields=library.LIST_FIELDS))[0], {}

	# subtitles

	def findSubtitles(self, server, ratingKey, language):
		"""@return: list of dict with key, title, languageCode, codec, providerTitle ..."""
		library = self.library
		library.lastError = None
		source = next(iter(library.getItem(ratingKey).get("MediaSources") or []), {}).get("Id") if library.isEmby else None
		found = library.read(library.doRequest(library.getUrl(f"/Items/{ratingKey}/RemoteSearch/Subtitles/{language}", MediaSourceId=source)), [])
		return [{
			"key": x["Id"], "title": x.get("Name") or "", "languageCode": x.get("ThreeLetterISOLanguageName") or x.get("Language") or language, "codec": x.get("Format") or "",
			"providerTitle": x.get("ProviderName") or "", "hearingImpaired": "1" if x.get("HearingImpaired") or x.get("IsHearingImpaired") else "0"
		} for x in found if x.get("Id")]

	def loadSubtitle(self, server, ratingKey, key):
		"""The server puts the file next to the title, and it is chosen for it. @return: whether it came"""
		library = self.library
		known = {x["id"] for x in library.getSubtitlesById(server, ratingKey)}
		path = f"/Items/{ratingKey}/RemoteSearch/Subtitles/{quote(str(key), safe='')}"
		if library.isEmby:
			path += f"?MediaSourceId={next(iter(library.getItem(ratingKey).get('MediaSources') or []), {}).get('Id') or ''}"
		if library.send(("POST", path, None)) is False:
			return False
		new = next((x for x in library.getSubtitlesById(server, ratingKey) if x["id"] not in known), None)
		if new:
			library.setSubtitleById(server, new["id"], new["partid"])
		return new is not None

	# lyrics

	def getLyrics(self, server, ratingKey):
		"""@return: the text of a file with times, None if there is none"""
		library = self.library
		if library.isEmby:  # they are a text track of the song
			source = next(iter(library.getItem(ratingKey).get("MediaSources") or []), {})
			track = next((x for x in source.get("MediaStreams") or [] if x.get("Type") == "Subtitle"), None)
			answer = library.read(library.doRequest(library.getContentUrl(None, f"/Items/{ratingKey}/{source.get('Id')}/Subtitles/{track['Index']}/Stream.js"))) if track else {}
			lines = [(x.get("StartPositionTicks"), x.get("Text")) for x in answer.get("TrackEvents") or []]
		else:
			lines = [(x.get("Start"), x.get("Text")) for x in library.ask(f"/Audio/{ratingKey}/Lyrics").get("Lyrics") or []]
			library.lastError = None  # most songs have none
		result = []
		for start, text in lines:
			seconds = (start or 0) / library.SECOND
			result.append(f"[{int(seconds // 60):02d}:{seconds % 60:05.2f}]{text or ''}" if start is not None else text or "")
		return "\n".join(result).encode("utf-8") or None

	# favourites

	def getAccountToken(self):
		return self.library.token or self.library.userName

	def getGuid(self, data):
		return data.get("ratingKey")

	def changeWatchlist(self, ratingKey):
		"""@return: whether it is a favourite now, None if the server did not take it"""
		library = self.library
		item = library.getItem(ratingKey)
		if not item:
			return None
		isWanted = not (item.get("UserData") or {}).get("IsFavorite")
		answer = library.send(("POST" if isWanted else "DELETE", library.getUserPath(f"/FavoriteItems/{ratingKey}"), None))
		return isWanted if answer is not False else None

	def getWatchlist(self, server):
		library = self.library
		if not library.userId:
			library.signIn()
		rows = library.getMixedContentFromSection(library.getItemsUrl(Filters="IsFavorite", Recursive="true", IncludeItemTypes=",".join(self.SEARCHED), SortBy="SortName", Fields=library.LIST_FIELDS))[0]
		if not rows:
			library.lastError = library.lastError or _("There are no favourites yet.")
		return rows, {}
