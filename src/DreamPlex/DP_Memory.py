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
from glob import escape, glob
from json import dump, load
from os import remove
from os.path import join
from urllib.parse import parse_qsl, urlencode, urlsplit

from Components.config import config

from .DPH_Common import printl2 as printl


class LibraryMemory:
	"""
	What was used last in a library: the view, the entry of its menu and the
	title the cursor was on. Kept in the config folder.
	"""

	FILE_NAME = "libraryMemory"
	LIMIT = 300  # lists, the oldest go first

	def __init__(self):
		self.lists = None
		self.current = ""  # the list that is open
		self.changed = False

	def isWanted(self):
		return config.plugins.dreamplex.rememberLibrary.value

	def getPath(self):
		return join(config.plugins.dreamplex.configfolderpath.value, self.FILE_NAME)

	def getLists(self):
		if self.lists is None:
			try:
				with open(self.getPath(), encoding="utf-8") as handle:
					lists = load(handle)
			except (OSError, ValueError):  # the first time, or broken
				lists = {}
			self.lists = lists if isinstance(lists, dict) else {}
		return self.lists

	def getKey(self, url):
		"""Server, path and filter of a list; "" for a search. No token goes into the file."""
		parts = urlsplit(str(url or ""))
		query = [x for x in parse_qsl(parts.query) if not x[0].startswith("X-Plex")]
		return "" if not parts.path or "query" in dict(query) else f"{parts.netloc}{parts.path}?{urlencode(query)}"

	def openList(self, url):
		self.current = self.getKey(url)

	def get(self, name, key=None):
		key = self.current if key is None else key
		entry = self.getLists().get(key) if key and self.isWanted() else None
		return entry.get(name) if isinstance(entry, dict) else None

	def set(self, name, value, key=None):
		"""
		@param value: None forgets it
		@param key: of getKey(), "" for a list that is not remembered, None for the one that is open
		"""
		key = self.current if key is None else key
		if key and self.isWanted() and self.get(name, key) != value:
			lists = self.getLists()
			entry = lists.pop(key, None)
			entry = entry if isinstance(entry, dict) else {}
			if value is None:
				entry.pop(name, None)
			else:
				entry[name] = value
			if entry:
				lists[key] = entry
			while len(lists) > self.LIMIT:
				del lists[next(iter(lists))]
			self.changed = True

	def save(self):
		if self.changed:
			self.changed = False
			try:
				with open(self.getPath(), "w", encoding="utf-8") as handle:
					dump(self.lists, handle)
			except OSError as e:
				printl(f"{self.getPath()}: {e}", self, "W")

	def forgetSavedLists(self):
		"""
		The files of whole libraries hold the marks for watched as well, and a
		server does not say that those have changed. Which library a title
		belongs to is not known everywhere, so all go; "sections.cache" stays.
		"""
		for name in glob(join(escape(config.plugins.dreamplex.cachefolderpath.value), "*_all.cache")):
			try:
				remove(name)
			except OSError as e:
				printl(f"{name}: {e}", self, "W")

	def getIndex(self, entries):
		"""@return: where the cursor was in this list, 0 if the title is gone"""
		wanted = self.get("title")
		return next((index for index, entry in enumerate(entries) if str(entry[1].get("ratingKey", "")) == wanted), 0) if wanted else 0

	def setTitle(self, entry):
		if entry is not None and entry[1].get("ratingKey"):
			self.set("title", str(entry[1]["ratingKey"]))


libraryMemory = LibraryMemory()
