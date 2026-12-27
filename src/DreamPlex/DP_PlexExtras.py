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
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from urllib.parse import quote
from xml.etree.ElementTree import Element

from . import _
from .DPH_Common import printl2 as printl


class PlexExtras:
	"""
	Requests to the server, and to the account at plex.tv, that go beyond the
	lists of a library. All of them wait for an answer: never on the main loop.
	"""

	CAN_RATE = True
	DISCOVER = "https://discover.provider.plex.tv"  # holds the watchlist of the account
	SEARCHED = ("movie", "show", "season", "episode", "artist", "album", "track", "collection")
	SUBTITLE_TRIES, SUBTITLE_PAUSE = 10, 1.5  # the server fetches the file after it has answered
	WATCHLIST_LIMIT = 100

	def __init__(self, plexInstance):
		self.plex = plexInstance

	def getListTexts(self):
		"""@return: name of the list, entry of the menu, what is shown after putting a title on it and taking it off"""
		return _("Watchlist"), _("Watchlist: put on it or take off"), _("It is on the watchlist now."), _("It is not on the watchlist any more.")

	def getUrl(self, server, path):
		return f"{self.plex.http}://{server}{path}"

	def ask(self, server, path):
		return self.plex.getXmlTreeFromUrl(self.getUrl(server, path))

	def readEntries(self, entries, url):
		"""@return: rows as the lists of a library have them, in the order given"""
		rows = []
		for entry in entries:
			tree = Element("MediaContainer")
			tree.append(entry)
			rows += self.plex.readMediaTree(tree, url, "Track" if entry.tag == "Track" else "Video", "play", "ShowMovies")[0]
		return rows

	def search(self, server, text):
		"""In all libraries of a server at once."""
		url = self.getUrl(server, f"/hubs/search?query={quote(text, safe='')}&limit=30")
		entries, known = [], set()
		for hub in self.plex.getXmlTreeFromUrl(url).iter("Hub"):
			for entry in hub:
				key = entry.get("ratingKey")
				if entry.tag in ("Video", "Directory", "Track") and entry.get("type") in self.SEARCHED and entry.get("key") and key and key not in known:
					known.add(key)
					entries.append(entry)
		if not entries:
			self.plex.lastError = self.plex.lastError or _("Nothing was found.")
		return self.readEntries(entries, url), {}

	# people

	def getPeople(self, server, ratingKey):
		"""@return: list of (name, role or "", "actor" or "director", number)"""
		tree = self.ask(server, f"/library/metadata/{ratingKey}")
		return [(x.get("tag"), x.get("role") or "", kind, x.get("id")) for tag, kind in (("Director", "director"), ("Role", "actor")) for x in tree.iter(tag) if x.get("tag") and x.get("id")]

	def getTitlesOf(self, server, kind, number):
		"""The films and shows of somebody, of all libraries."""
		titles = []
		for library in self.ask(server, "/library/sections").iter("Directory"):
			read = {"movie": self.plex.getMoviesFromSection, "show": self.plex.getShowsFromSection}.get(library.get("type"))
			if read is not None:
				titles += read(self.getUrl(server, f"/library/sections/{library.get('key')}/all?{kind}={number}"))[0]
		return titles, {}

	# rating

	def rate(self, server, ratingKey, stars):
		"""@param stars: 1 to 5, None takes the rating back"""
		path = f"/:/rate?key={ratingKey}&identifier=com.plexapp.plugins.library&rating={stars * 2 if stars else -1}"
		return self.plex.doRequest(self.getUrl(server, path), myType="PUT") is not False

	# subtitles

	def findSubtitles(self, server, ratingKey, language):
		"""
		The server asks the services it knows.
		@param language: two letters
		@return: list of dict with key, title, languageCode, codec, providerTitle ...
		"""
		tree = self.ask(server, f"/library/metadata/{ratingKey}/subtitles?language={language}&hearingImpaired=0&forced=0")
		return [dict(x.items()) for x in tree.iter("Stream") if x.get("key")]

	def loadSubtitle(self, server, ratingKey, key):
		"""The server puts the file next to the title, and it is chosen for it. @return: whether it came"""
		known = {x["id"] for x in self.plex.getSubtitlesById(server, ratingKey)}
		if self.plex.doRequest(self.getUrl(server, f"/library/metadata/{ratingKey}/subtitles?key={quote(key, safe='')}"), myType="PUT") is False:
			return False
		for x in range(self.SUBTITLE_TRIES):
			new = [y for y in self.plex.getSubtitlesById(server, ratingKey) if y["id"] not in known]
			if known and new:
				self.plex.setSubtitleById(server, new[0]["id"], new[0]["partid"])
				return True
			sleep(self.SUBTITLE_PAUSE)
		return False

	# lyrics

	def getLyrics(self, server, ratingKey):
		"""@return: the file as the server sends it, None if there is none"""
		stream = next((x for x in self.ask(server, f"/library/metadata/{ratingKey}").iter("Stream") if x.get("streamType") == "4" and x.get("key")), None)
		return (self.plex.doRequest(self.getUrl(server, stream.get("key"))) or None) if stream is not None else None

	# watchlist

	def getAccountToken(self):
		"""@return: None without an account, and for a Home user whose own token is not here: the list would be the one of the owner"""
		token = self.plex.serverConfig_myplexToken
		settings = self.plex.getServerConfig()
		if settings.myplexHomeUsers.value and settings.myplexCurrentHomeUser.value and str(settings.myplexCurrentHomeUserId.value) != str(settings.myplexId.value) and token == settings.myplexToken.value:
			return None
		return token if token not in (None, False, "", "None", "False", "ERROR") else None

	def askAccount(self, path, myType="GET"):
		return self.plex.doRequest(f"{self.DISCOVER}{path}", myType=myType, extraHeaders={"X-Plex-Token": self.getAccountToken(), "Accept": "application/xml"})

	def readAccount(self, path):
		return self.plex.readXml(self.askAccount(path), path)

	def getGuid(self, data):
		"""@return: what a title is called at plex.tv, None for one it does not know. An episode stands for its show."""
		name = {"episode": "grandparentGuid", "season": "parentGuid"}.get(data.get("type"), "guid")
		guid = data.get(name) or ""
		return guid.rsplit("/", 1)[-1] if guid.startswith(("plex://movie/", "plex://show/")) else None

	def changeWatchlist(self, guid):
		"""On it or off it. @return: whether it is on it now, None if the account did not take it"""
		path = f"/library/metadata/{guid}/userState"
		state = self.askAccount(path)
		if state is False:
			return None
		wanted = not any(x.get("watchlistedAt") for x in self.plex.readXml(state, path).iter("UserState"))
		answer = self.askAccount(f"/actions/{'addToWatchlist' if wanted else 'removeFromWatchlist'}?ratingKey={guid}", myType="PUT")
		return wanted if answer is not False else None

	def getWatchlist(self, server):
		"""Titles of the account. What this server has can be played, the others are only shown."""
		self.plex.lastError = None  # of a request before
		tree = self.readAccount(f"/library/sections/watchlist/all?sort=watchlistedAt:desc&X-Plex-Container-Start=0&X-Plex-Container-Size={self.WATCHLIST_LIMIT}")
		entries = [x for x in tree if x.tag in ("Video", "Directory") and x.get("ratingKey")]
		with ThreadPoolExecutor(max_workers=6) as pool:
			rows = list(pool.map(lambda x: self.findOnServer(server, x), entries))
		if not rows:
			self.plex.lastError = self.plex.lastError or _("Nothing is on the watchlist.")
		return [x for x in rows if x[1]["tagType"] != "Online"] + [x for x in rows if x[1]["tagType"] == "Online"], {}

	def findOnServer(self, server, entry):
		path = f"/library/all?guid={quote(entry.get('guid') or '', safe='')}&X-Plex-Container-Start=0&X-Plex-Container-Size=5"
		found = []
		if entry.get("guid"):
			tree = self.ask(server, path)
			# only what is this title: a server that does not know the filter sends all it has
			found = self.readEntries([x for x in tree if x.tag in ("Video", "Directory") and x.get("guid") == entry.get("guid")][:1], self.getUrl(server, path))
		if found:
			return found[0]
		data = {x: entry.get(x, "") for x in ("title", "year", "summary", "tagline", "type", "ratingKey", "duration", "audienceRating", "contentRating")}
		picture = entry.get("thumb") or ""
		data.update({"tagType": "Online", "server": server, "thumb": self.plex.photoTranscode(server, picture) if picture.startswith("http") else ""})
		printl(f"only on the watchlist: {data['title']}", self, "D")
		return data["title"], data, None, None, ""
