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
from os.path import exists
from threading import Event
from time import monotonic, sleep
from xml.etree.ElementTree import fromstring

from enigma import getDesktop

from Components.config import config

from .__common__ import downloadToFile, printl2 as printl, runInThread
from .DP_ViewFactory import getViews
from .DP_Wall import DPS_BannerWall, DPS_PosterWall, pictureFiles


class NewTitles:
	"""
	Loads the pictures of the films and shows that came last to a library, so
	that they are there when it is opened. Nothing is shown and nothing waits.
	"""

	COUNT = 50  # titles of each library
	PAUSE = 60 * 60  # seconds until a library is looked at again
	BREATH = 0.1  # leaves the server and the receiver some air
	KINDS = {"movie": "movies", "show": "shows"}

	def __init__(self):
		self.lastLook = {}  # address of a library: when
		self.stopped = Event()  # each run has its own: one that was stopped may still be busy

	def getSizes(self, libraryName):
		"""@return: set of (kind, width, height) that the lists and the walls want"""
		sizes = set()
		for view in getViews(libraryName):
			settings = view[2]["settings"]
			for kind in ("poster", "backdrop"):
				sizes.add((kind, int(settings[f"{kind}Width"]), int(settings[f"{kind}Height"])))
		screen = getDesktop(0).size()
		walls = [DPS_PosterWall] + ([DPS_BannerWall] if libraryName == "shows" else [])
		for wall in walls:
			width, height = wall.getLayout()[1][2:4]
			sizes.add((wall.KIND, width * screen.width() // 1280, height * screen.height() // 720))
		return sizes

	def start(self, plexInstance, entries):
		"""@param entries: of the menu of a server, those that are no library are left out"""
		jobs = []
		if config.plugins.dreamplex.newTitles.value:
			now = monotonic()
			for entry in entries:
				data = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
				url = data.get("contentUrl", "")
				libraryName = self.KINDS.get(data.get("type"))
				if libraryName and data.get("isSectionRoot") and now - self.lastLook.get(url, -self.PAUSE) >= self.PAUSE:
					self.lastLook[url] = now
					jobs.append((url, self.getSizes(libraryName)))
		if jobs:
			self.stopped = stopped = Event()
			runInThread(lambda: self.work(plexInstance, jobs, stopped), self.onDone, screen=None)  # goes on when the menu is closed

	def stop(self):
		"""A film wants the network and the disk for itself."""
		if not self.stopped.is_set():
			self.stopped.set()
			self.lastLook.clear()  # the next time from the start, what is there is not loaded again

	def onDone(self, count, error):
		printl(f"pictures of new titles: {count}, error: {error}", self, "I")

	def work(self, plexInstance, jobs, stopped):
		count = 0
		for url, sizes in jobs:
			for data in self.getTitles(plexInstance, url):
				for kind, width, height in sorted(sizes):
					address = pictureFiles.getUrl(data, kind, width, height)
					target = pictureFiles.getFile(plexInstance, data, kind, width, height)
					if stopped.is_set():
						return count
					if address and not exists(target):
						headers = plexInstance.get_hTokenForServer(data["server"]) or {}
						count += self.load(address, target, headers)
						sleep(self.BREATH)
		return count

	def load(self, address, target, headers):
		answer = []
		downloadToFile(address, target, headers, lambda name, error: answer.append(error), inThread=False)
		return int(answer == [None])

	def getTitles(self, plexInstance, url):
		"""One request for the newest ones, not the whole library."""
		url = url if url.endswith("/all") else f"{url}/all"
		server = str(plexInstance.getServerFromURL(url))
		try:
			tree = fromstring(plexInstance.doRequest(f"{url}?sort=addedAt:desc", extraHeaders={"X-Plex-Container-Start": "0", "X-Plex-Container-Size": str(self.COUNT)}))
		except Exception as error:  # not reachable, or no list: the next time
			printl(f"{url}: {error}", self, "W")
			tree = []
		titles = [dict(x.items(), server=server) for x in list(tree)[:self.COUNT]]
		for data, entry in zip(titles, tree):
			plexInstance.addImageData(data, entry, server)
		return titles


newTitles = NewTitles()
