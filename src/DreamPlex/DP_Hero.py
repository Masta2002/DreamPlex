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
from enigma import eTimer

from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.ProgressBar import ProgressBar

from . import _
from .DP_SkinLook import skinLook
from .DP_Wall import DPS_TitleDetails, PictureLoader, titleTexts
from .DPH_Common import runInThread


class HeroBanner:
	"""
	Suggestions in the menu of a server that take turns: what was started, then
	what is new. After an idea of the skin Carousel.

	For skinners: only a skin with "heroTitle" in DPS_ServerMenu has it, and the
	menus as a list on the left (DP_MenuLeft). The others are "heroPoster" (Pixmap), "heroMeta", "heroSummary", "heroKind",
	"heroKey" (Label, for the blue key), "heroBack" (Label, behind all of it),
	"heroFrame" (Label, shown while OK belongs to the banner) and "heroProgress"
	(progress).
	"""

	LIMIT = 8
	SECONDS = 10  # for each title
	TEXTS = ("heroTitle", "heroMeta", "heroSummary", "heroKind", "heroKey", "heroBack")

	def __init__(self, screen):
		self.screen = screen
		self.entries = []
		self.index = 0
		self.seconds = 0
		self.selected = False
		self.askedFor = None  # the Home user and what is hidden
		for name in self.TEXTS + ("heroFrame",):
			screen[name] = Label("")
		screen["heroPoster"] = Pixmap()
		screen["heroProgress"] = ProgressBar()
		self.pictures = PictureLoader(screen, self.showPicture)
		self.timer = eTimer()
		self.timer.callback.append(self.tick)
		screen.onLayoutFinish.append(self.hide)
		screen.onLayoutFinish.append(self.showWholeSummary)
		screen.onShow.append(self.resume)
		screen.onHide.append(self.timer.stop)
		screen.onClose.append(self.close)

	def close(self):
		self.timer.stop()
		self.pictures.close()

	def showWholeSummary(self):
		skinLook.showWholeLines(self.screen["heroSummary"], 17)

	def isInSkin(self):
		return bool(self.screen["heroTitle"].skinAttributes)  # an instance is there without it, too. None (openATV) or empty (OpenViX)

	def hide(self):
		for name in self.TEXTS + ("heroFrame", "heroPoster", "heroProgress"):
			self.screen[name].hide()

	def load(self, plexInstance, menu, hiddenSections=()):
		"""
		@param menu: entries of the server, the first library says where it is
		@param hiddenSections: numbers of the libraries that are left out
		"""
		user = plexInstance.getServerConfig().myplexCurrentHomeUserId.value, sorted(hiddenSections)
		address = next((x[3].get("address") for x in menu if len(x) > 3 and isinstance(x[3], dict) and x[3].get("isSectionRoot") and x[3].get("address")), None)
		if address and user != self.askedFor and self.isInSkin() and config.plugins.dreamplex.heroBanner.value:
			self.askedFor = user
			runInThread(lambda: self.fetch(plexInstance, address, set(hiddenSections)), lambda entries, error: self.onEntries(entries, error) if user == self.askedFor else None, screen=self.screen)

	def fetch(self, plexInstance, address, hidden):
		entries, known, limit = [], set(), self.LIMIT
		if config.plugins.dreamplex.heroWithoutHidden.value:
			libraries = plexInstance.getXmlTreeFromUrl(plexInstance.getContentUrl(address, "/library/sections"))
			if not len(libraries):
				return []  # not known what is hidden, so nothing is shown
			hidden = hidden | {x.get("key") for x in libraries.iter("Directory") if x.get("hidden", "0") != "0"}
		if hidden:
			hidden.add(None)  # a title that does not say where it is from
			limit *= 5  # some of them are left out
		for path, kind in (("/library/onDeck", _("Continue watching")), ("/library/recentlyAdded", _("New"))):
			titles = plexInstance.getMixedContentFromSection(plexInstance.getContentUrl(address, path), limit=limit)[0]
			for entry in titles:
				key = entry[1].get("ratingKey")
				if (entry[1].get("tagType") == "Video" or entry[1].get("type") == "season") and key not in known and entry[1].get("librarySectionID") not in hidden:
					known.add(key)
					entries.append((kind, entry))
		return entries[:self.LIMIT]

	def onEntries(self, entries, error):
		self.timer.stop()  # it counts on the titles before
		self.entries = entries or []
		if self.entries:
			for name in self.TEXTS:
				self.screen[name].show()
			self.screen["heroKey"].setText(_("Open"))
			if len(self.entries) > 1:
				self.screen["heroProgress"].show()
			else:
				self.screen["heroProgress"].hide()
			self.showEntry(0)
			self.resume()
		else:  # nothing, or nothing for the user that was switched to
			self.pictures.clear()
			self.selected = False
			self.hide()

	def resume(self):
		# the answer can come when something else is on the screen already
		if len(self.entries) > 1 and getattr(self.screen, "shown", True):
			self.timer.start(1000, False)

	def tick(self):
		if not self.selected:  # it stays while OK belongs to it
			self.seconds += 1
			if self.seconds >= self.SECONDS:
				self.showEntry((self.index + 1) % len(self.entries))
			self.screen["heroProgress"].setValue(100 - self.seconds * 100 // self.SECONDS)

	def showEntry(self, index):
		self.index, self.seconds = index, 0
		kind, entry = self.entries[index]
		data = entry[1]
		self.screen["heroKind"].setText(kind)
		self.screen["heroTitle"].setText(titleTexts.getFullName(data))
		self.screen["heroMeta"].setText(titleTexts.getInfo(data))
		self.screen["heroSummary"].setText(data.get("summary", ""))
		self.screen["heroPoster"].hide()
		self.pictures.clear()
		instance = self.screen["heroPoster"].instance
		if instance is not None:
			self.pictures.add("heroPoster", data, "poster", instance.size().width(), instance.size().height())

	def showPicture(self, name, picture):
		self.screen[name].instance.setPixmap(picture)
		self.screen[name].show()

	def select(self, selected):
		"""@return: whether something changed"""
		selected = selected and bool(self.entries)
		changed = selected != self.selected
		self.selected = selected
		if selected:
			self.screen["heroFrame"].show()
		else:
			self.screen["heroFrame"].hide()
		return changed

	def move(self, step):
		"""Left and right, while OK belongs to it. @return: whether it did"""
		if self.selected:
			self.showEntry((self.index + step) % len(self.entries))
		return self.selected

	def open(self):
		if self.entries:
			self.screen.session.openWithCallback(self.onClosed, DPS_TitleDetails, self.entries[self.index][1], "mixed")

	def onClosed(self, entry=None):
		if entry is not None and self.entries:
			self.entries[self.index] = (self.entries[self.index][0], entry)
