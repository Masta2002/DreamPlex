# -*- coding: utf-8 -*-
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
from os.path import exists, join

from enigma import ePicLoad, ePoint, eSize

from Components.ActionMap import ActionMap
from Components.config import config
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from . import _, ngettext
from .__common__ import downloadToFile, durationToTime, fireAndForget, runInThread
from .DPH_Singleton import Singleton
from .DP_Display import ShowsOnDisplay
from .DP_Memory import libraryMemory
from .DP_ThreeD import threeD


class TitleTexts:
	"""The lines about a title, made of what the server sent. No enigma2 in here."""

	STATES = {"seen": "\u2713", "started": "\u25d0"}

	def getName(self, data):
		"""An episode in a mixed list says little without its show."""
		title = data.get("title", "")
		show = data.get("grandparentTitle", "")
		return f"{show} - {title}" if data.get("type") == "episode" and show else title

	def getInfo(self, data):
		parts = [str(data.get("year", ""))]
		if data.get("type") == "show":
			parts.append(ngettext("%d season", "%d seasons", self.getNumber(data, "childCount")) % self.getNumber(data, "childCount"))
			parts.append(ngettext("%d episode", "%d episodes", self.getNumber(data, "leafCount")) % self.getNumber(data, "leafCount"))
		elif self.getNumber(data, "duration"):
			parts.append(durationToTime(data["duration"]))
		if data.get("rating") or data.get("audienceRating"):
			parts.append("\u2605 " + str(data.get("rating") or data.get("audienceRating")))
		parts.append(data.get("contentRating", "").split("/")[-1])
		media = data.get("mediaDataArr") or [{}]
		resolution = media[0].get("videoResolution", "")
		parts.append(f"{resolution}p" if resolution.isdigit() else resolution.upper())
		parts.append("3D" if threeD.getMode(data) != threeD.OFF else "")
		parts.append((media[0].get("audioCodec") or "").upper())
		parts.append(data.get("genre", ""))
		return "   ".join(x for x in parts if x)

	def getNumber(self, data, name):
		try:
			return int(data.get(name) or 0)
		except ValueError:
			return 0

	def getState(self, entry):
		return self.STATES.get(entry[3], "")

	def getPeople(self, data):
		lines = [(_("Director: %s"), data.get("director")), (_("Cast: %s"), data.get("cast"))]
		return "\n".join(text % value for text, value in lines if value)


	def getFullName(self, data):
		"""an episode says little without its show"""
		show = data.get("grandparentTitle", "") if data.get("type") == "episode" else ""
		return f"{show} - {self.getName(data)}" if show else self.getName(data)


titleTexts = TitleTexts()


class PictureFiles:
	"""Where a picture comes from and under which name it is kept."""

	def getUrl(self, data, kind, width, height):
		url = data.get({"poster": "thumb", "banner": "banner"}.get(kind, "art"), "")
		if data.get("type") == "episode":  # their lists have the two the other way round
			url = data.get("parentThumb") or data.get("art", "") if kind == "poster" else data.get("thumb") or data.get("art", "")
		return url.replace("&width=999&height=999", f"&width={width}&height={height}")

	def getFile(self, plexInstance, data, kind, width, height):
		"""The lists use the same names, so a poster of the same size is only loaded once."""
		return join(config.plugins.dreamplex.mediafolderpath.value, f"{plexInstance.getServerName().lower()}_{data.get('ratingKey', 'temp')}_{kind}_{width}x{height}_v2.jpg")


pictureFiles = PictureFiles()


class PictureLoader:
	"""
	Pictures for several places of a screen: a few are loaded at a time and
	they are decoded one after the other. A new page forgets the old one.
	"""

	DOWNLOADS = 4

	def __init__(self, screen, onPicture):
		"""@param onPicture: callable(place, picture)"""
		self.screen = screen
		self.onPicture = onPicture
		self.waiting = []
		self.running = 0
		self.decoding = []
		self.current = None
		self.page = 0
		self.picload = ePicLoad()
		self.picload.PictureData.get().append(self.onDecoded)

	def clear(self):
		self.page += 1
		self.waiting = []
		self.decoding = []

	def close(self):
		self.clear()
		self.picload.PictureData.get().remove(self.onDecoded)

	def add(self, place, data, kind, width, height):
		url = pictureFiles.getUrl(data, kind, width, height)
		if url:
			self.waiting.append((self.page, place, url, pictureFiles.getFile(Singleton().getPlexInstance(), data, kind, width, height), width, height))
			self.next()

	def next(self):
		while self.waiting and self.running < self.DOWNLOADS:
			job = self.waiting.pop(0)
			page, _place, url, target = job[:4]
			if exists(target):
				self.decode(job)
			else:
				plexInstance = Singleton().getPlexInstance()
				headers = plexInstance.get_hTokenForServer(plexInstance.getServerFromURL(url)) or {}
				self.running += 1
				downloadToFile(url, target, headers, lambda name, error, job=job: self.onLoaded(job, error), screen=self.screen)

	def onLoaded(self, job, error):
		self.running -= 1
		if error is None and job[0] == self.page:
			self.decode(job)
		self.next()

	def decode(self, job):
		self.decoding.append(job)
		if self.current is None:
			self.decodeNext()

	def decodeNext(self):
		self.current = self.decoding.pop(0) if self.decoding else None
		if self.current is not None:
			target, width, height = self.current[3:]
			self.picload.setPara((width, height, 1, 1, False, 1, "#00000000"))
			if self.picload.startDecode(target) != 0:
				self.decodeNext()

	def onDecoded(self, info=None):
		picture = self.picload.getData()
		job = self.current
		if job is not None and job[0] == self.page and picture is not None:
			self.onPicture(job[1], picture)
		self.decodeNext()


class PlaysTitles:
	"""What the wall and the page of a title have in common: starting the player."""

	def play(self, entries, index, libraryName, resume=False, extra=False):
		from .DP_Player import DP_Player  # loads the whole info bar of enigma2, so only when something is played
		serverConfig = Singleton().getPlexInstance().g_serverConfig
		playbackMode = "1" if extra else serverConfig.playbackType.value
		subtitleData = None
		self.session.openWithCallback(self.onPlayerClosed, DP_Player, entries, index, libraryName, not extra and len(entries) > 1, False, playbackMode, forceResume=resume, isExtraData=extra, subtitleData=subtitleData)

	def onPlayerClosed(self, answer=None):
		if answer and answer[0]:  # left while the title goes on, which only the lists can show
			self.session.nav.stopService()
		self.afterPlayer()

	def afterPlayer(self):
		"""Each screen shows on its own what has changed."""

	def fetchState(self, entry):
		"""@return: the entry with what the server knows now about seen and where to resume"""
		plexInstance = Singleton().getPlexInstance()
		data = entry[1]
		titles = plexInstance.getMoviesFromSection(f"{plexInstance.http}://{data['server']}/library/metadata/{data['ratingKey']}")[0]
		if titles:
			fresh = titles[0]
			data = dict(data, viewOffset=fresh[1].get("viewOffset", 0), viewCount=fresh[1].get("viewCount", 0))
			entry = (entry[0], data, entry[2], fresh[3]) + entry[4:]
		return entry

	def setWatched(self, entry, isWatched):
		url = entry[2]["watchedURL" if isWatched else "unwatchURL"]
		fireAndForget(lambda: Singleton().getPlexInstance().doRequest(url))
		entry[1]["viewCount"] = int(isWatched)
		entry[1]["viewOffset"] = 0
		return entry[:3] + ("seen" if isWatched else "unseen",) + entry[4:]


class DPS_PosterWall(ShowsOnDisplay, Screen, PlaysTitles):
	"""
	The titles of a library as a wall of posters.

	For skinners: "Title"; for each of the places "poster0" ...
	(Pixmap), "name0" ... (Label, shown as long as there is no picture) and
	"state0" ... (Label, one character: watched or started); "frame" (Label,
	moves behind the selected poster and is larger by FRAME on each side),
	"title", "info", "summary", "position", "status" (Label), "key_red" and
	"key_green", "key_yellow", "key_blue" (StaticText). The names of the screen
	are DPS_PosterWall and the one with the size, which counts first:
	DPS_PosterWallSmall (13 x 3 places), DPS_PosterWallNormal (9 x 2),
	DPS_PosterWallLarge (6 x 2); the banners are DPS_BannerWall (3 x 5).
	"""

	ALLOW_SUSPEND = True  # OpenViX: else the power key does nothing in here

	KIND = "poster"
	# columns, rows, size of a place, height of the area with the places
	SIZES = {"Small": (13, 3, 80, 120, 400), "Normal": (9, 2, 122, 183, 400), "Large": (6, 2, 164, 246, 520)}
	GAP = 15
	FRAME = 4

	@classmethod
	def getLayout(cls):
		size = str(config.plugins.dreamplex.coverSize.value)
		return f"DPS_PosterWall{size}", cls.SIZES[size]

	def buildSkin(self):
		places = []
		left = (1280 - self.columns * (self.width + self.GAP) + self.GAP) // 2
		step = (self.areaHeight + self.GAP) // self.rows
		below = 70 + self.areaHeight
		for index in range(self.columns * self.rows):
			x, y = left + index % self.columns * (self.width + self.GAP), 70 + index // self.columns * step
			places.append(f"""
		<widget name="name{index}" position="{x},{y}" size="{self.width},{self.height}" font="Regular;18" backgroundColor="#00303030" foregroundColor="#00ffffff" horizontalAlignment="center" verticalAlignment="center" zPosition="1" />
		<widget name="poster{index}" position="{x},{y}" size="{self.width},{self.height}" scale="1" zPosition="2" />
		<widget name="state{index}" position="{x + self.width - 28},{y}" size="28,28" font="Regular;20" backgroundColor="#40000000" foregroundColor="#00e69405" horizontalAlignment="center" verticalAlignment="center" zPosition="3" />""")
		keys = "".join(f"""
		<widget source="key_{name}" render="Label" position="{30 + index * 210},675" size="200,35" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="{color}" horizontalAlignment="center" verticalAlignment="center" conditional="key_{name}" />""" for index, (name, color) in enumerate((("red", "#009f1313"), ("green", "#001f771f"), ("yellow", "#00a08500"), ("blue", "#0018188b"))))
		# with large pictures there is no room for it
		summary = f"""
		<widget name="summary" position="30,{below + 72}" size="1220,{592 - below}" font="Regular;20" foregroundColor="#00b0b0b0" backgroundColor="#00101010" />""" if below < 560 else ""
		return f"""
	<screen name="DPS_PosterWall" position="0,0" size="1280,720" flags="wfNoBorder" backgroundColor="#00101010" resolution="1280,720">
		<widget source="Title" render="Label" position="30,15" size="900,40" font="Regular;28" foregroundColor="#00ffffff" backgroundColor="#00101010" verticalAlignment="center" />
		<widget name="position" position="1000,15" size="250,40" font="Regular;22" foregroundColor="#00b0b0b0" backgroundColor="#00101010" horizontalAlignment="right" verticalAlignment="center" />
		<widget name="status" position="30,70" size="1220,{self.areaHeight - 17}" font="Regular;26" foregroundColor="#00ffffff" backgroundColor="#00101010" horizontalAlignment="center" verticalAlignment="center" zPosition="5" />
		<widget name="frame" position="{left - self.FRAME},66" size="{self.width + 2 * self.FRAME},{self.height + 2 * self.FRAME}" backgroundColor="#00e69405" zPosition="0" />{"".join(places)}
		<widget name="title" position="30,{below}" size="1220,36" font="Regular;28" foregroundColor="#00e69405" backgroundColor="#00101010" verticalAlignment="center" />
		<widget name="info" position="30,{below + 38}" size="1220,30" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#00101010" verticalAlignment="center" />
{keys}{summary}
	</screen>"""

	def __init__(self, session, libraryName, loadLibrary, title="", isLibrary=True):
		"""@param loadLibrary: callable without arguments, gives the list and its header"""
		name, layout = self.getLayout()
		self.columns, self.rows, self.width, self.height, self.areaHeight = layout
		self.skin = self.buildSkin()
		Screen.__init__(self, session)
		self.initDisplay()
		self.skinName = [name, "DPS_PosterWall"] if self.KIND == "poster" else [name]
		self.isLibrary = isLibrary  # else what a title of it holds, a collection
		self.libraryName = libraryName
		self.loadLibrary = loadLibrary
		self.setTitle(title or _("Poster wall"))
		self.entries = []
		self.index = 0
		self.page = -1
		self.places = self.columns * self.rows
		for index in range(self.places):
			self[f"name{index}"] = Label("")
			self[f"poster{index}"] = Pixmap()
			self[f"state{index}"] = Label("")
		for name in ("frame", "title", "info", "summary", "position", "status"):
			self[name] = Label("")
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText(_("Play"))
		self["key_yellow"] = StaticText(_("Watched"))
		self["key_blue"] = StaticText(_("Other view"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "NumberActions", "ChannelSelectBaseActions"], {
			"ok": self.keyOk,
			"cancel": self.keyCancel,
			"red": self.keyCancel,
			"green": self.keyPlay,
			"yellow": self.keyWatched,
			"blue": self.keyView,
			"left": lambda: self.move(-1),
			"right": lambda: self.move(1),
			"up": lambda: self.move(-self.columns),
			"down": lambda: self.move(self.columns),
			"nextBouquet": lambda: self.move(-self.places),
			"prevBouquet": lambda: self.move(self.places),
			**{str(x): lambda digit=x: self.jumpToLetter(digit) for x in range(2, 10)}
		}, -1)
		self.pictures = PictureLoader(self, self.showPicture)
		self.onLayoutFinish.append(self.reload)
		self.onClose.append(self.pictures.close)

	def remember(self):
		if self.isLibrary:
			if self.entries:
				libraryMemory.setTitle(self.entries[self.index])
			libraryMemory.save()

	def reload(self):
		if not self.entries:
			self["frame"].hide()
			self["status"].setText(_("Loading..."))
		runInThread(self.loadLibrary, self.onLibrary, screen=self)

	def onLibrary(self, library, error):
		self.entries = list(library[0]) if library else []
		if self.entries:
			self["status"].hide()
			self["frame"].show()
			self.page = -1
			if self.isLibrary and not self.index:
				self.index = libraryMemory.getIndex(self.entries)
			self.select(min(self.index, len(self.entries) - 1))
		else:
			for index in range(self.places):
				self.clearPlace(index)
			self["frame"].hide()
			self["status"].setText(str(error or Singleton().getPlexInstance().getLastErrorMessage() or _("No data in this section!")))
			self["status"].show()

	def clearPlace(self, index):
		for name in ("name", "poster", "state"):
			self[f"{name}{index}"].hide()

	def move(self, step):
		if self.entries:
			last = len(self.entries) - 1
			target = self.index + step
			if abs(step) == 1:  # over the ends to the other side
				target %= len(self.entries)
			elif target > last:
				target = last if self.index // self.columns < last // self.columns else self.index
			elif target < 0:
				target = self.index % self.columns if self.index >= self.columns else self.index
			self.select(target)

	def jumpToLetter(self, digit):
		"""Keys as on a phone: the next title that begins with one of its letters."""
		letters = {2: "ABC", 3: "DEF", 4: "GHI", 5: "JKL", 6: "MNO", 7: "PQRS", 8: "TUV", 9: "WXYZ"}[digit]
		for step in range(1, len(self.entries)):
			index = (self.index + step) % len(self.entries)
			name = self.entries[index][1].get("titleSort") or self.entries[index][0]
			previous = self.entries[index - 1][1].get("titleSort") or self.entries[index - 1][0]
			if name[:1].upper() in letters and name[:1].upper() != previous[:1].upper():
				self.select(index)
				break

	def select(self, index):
		self.index = index
		if index // self.places != self.page:
			self.page = index // self.places
			self.showPage()
		place = index % self.places
		if self["frame"].instance is not None:
			position = self[f"poster{place}"].instance.position()
			size, poster = self["frame"].instance.size(), self[f"poster{place}"].instance.size()
			self["frame"].instance.move(ePoint(position.x() - (size.width() - poster.width()) // 2, position.y() - (size.height() - poster.height()) // 2))
		data = self.entries[index][1]
		self["title"].setText(titleTexts.getName(data))
		self["info"].setText(titleTexts.getInfo(data))
		self["summary"].setText(data.get("summary") or data.get("parentSummary", ""))
		self["position"].setText(f"{index + 1}/{len(self.entries)}")
		self.showOnDisplay(data)

	def showPage(self):
		self.pictures.clear()
		first = self.page * self.places
		for place in range(self.places):
			self.clearPlace(place)
			if first + place < len(self.entries):
				entry = self.entries[first + place]
				self[f"name{place}"].setText(titleTexts.getName(entry[1]))
				self[f"name{place}"].show()
				self.showState(place, entry)
				size = self.getPosterSize(place)
				self.pictures.add(place, entry[1], self.KIND, size.width(), size.height())

	def showState(self, place, entry):
		state = titleTexts.getState(entry)
		self[f"state{place}"].setText(state)
		if state:
			self[f"state{place}"].show()
		else:
			self[f"state{place}"].hide()

	def getPosterSize(self, place):
		instance = self[f"poster{place}"].instance
		return instance.size() if instance is not None else eSize(self.width, self.height)

	def showPicture(self, place, picture):
		self[f"poster{place}"].instance.setPixmap(picture)
		self[f"poster{place}"].show()

	def keyOk(self):
		if self.entries:
			entry = self.entries[self.index]
			data = entry[1]
			if data.get("tagType") in ("Video", "Track") or data.get("type") in ("show", "season"):
				self.session.openWithCallback(self.onDetailsClosed, DPS_TitleDetails, entry, self.libraryName)
			else:  # a collection or a folder
				plexInstance = Singleton().getPlexInstance()
				self.session.open(DPS_PosterWall, "mixed", lambda: plexInstance.getMixedContentFromSection(entry[4]), entry[0], False)

	def afterPlayer(self):
		index = self.index
		entry = self.entries[index]
		runInThread(lambda: self.fetchState(entry), lambda fresh, error: self.replace(fresh) if fresh and index == self.index else None, screen=self)

	def onDetailsClosed(self, entry=None):
		if entry is not None and self.entries:
			self.replace(entry)

	def replace(self, entry):
		self.entries[self.index] = entry
		self.showState(self.index % self.places, entry)

	def keyPlay(self):
		if self.entries and self.entries[self.index][1].get("tagType") == "Video":
			self.play([self.entries[self.index]], 0, self.libraryName, resume=self.entries[self.index][3] == "started")
		else:
			self.keyOk()

	def keyWatched(self):
		if self.entries and self.entries[self.index][2]:
			entry = self.entries[self.index]
			self.replace(self.setWatched(entry, entry[3] != "seen"))

	def keyView(self):
		self.remember()
		self.close((1, ))  # DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW

	def keyCancel(self):
		self.remember()
		self.close(None)


class DPS_BannerWall(DPS_PosterWall):
	"""Shows with their banners. For skinners: as DPS_PosterWall."""

	KIND = "banner"

	@classmethod
	def getLayout(cls):
		return "DPS_BannerWall", (3, 5, 396, 73, 440)


class DPS_TitleDetails(ShowsOnDisplay, Screen, PlaysTitles):
	"""
	All about a title. The tabs of a show are its seasons, those of a film are
	the ways to play it, the extras and similar titles.

	For skinners: "backdrop" and "poster" (Pixmap), "title", "info", "tagline",
	"summary", "people", "status" (Label), "tab0" ... "tab6" (Label, the
	selected one is "tabSelected", which moves in front of it), "list" (list),
	"key_red", "key_green", "key_yellow" (StaticText).
	"""

	ALLOW_SUSPEND = True  # OpenViX: else the power key does nothing in here
	TABS = 7

	def buildSkin(self):
		tabs = "".join(f"""
		<widget name="tab{index}" position="{30 + index * 174},370" size="170,36" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#00303030" horizontalAlignment="center" verticalAlignment="center" zPosition="2" />""" for index in range(self.TABS))
		return f"""
	<screen name="DPS_TitleDetails" position="0,0" size="1280,720" flags="wfNoBorder" backgroundColor="#00101010" resolution="1280,720">
		<widget name="backdrop" position="640,0" size="640,360" scale="1" zPosition="0" />
		<widget name="poster" position="30,30" size="210,315" scale="1" zPosition="1" />
		<widget name="title" position="260,25" size="990,50" font="Regular;34" foregroundColor="#00ffffff" backgroundColor="#50101010" verticalAlignment="center" zPosition="2" />
		<widget name="info" position="260,75" size="990,30" font="Regular;20" foregroundColor="#00e69405" backgroundColor="#50101010" verticalAlignment="center" zPosition="2" />
		<widget name="tagline" position="260,105" size="990,30" font="Regular;20" foregroundColor="#00b0b0b0" backgroundColor="#50101010" verticalAlignment="center" zPosition="2" />
		<widget name="summary" position="260,135" size="990,155" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#50101010" zPosition="2" />
		<widget name="people" position="260,290" size="990,55" font="Regular;18" foregroundColor="#00b0b0b0" backgroundColor="#50101010" zPosition="2" />{tabs}
		<widget name="tabSelected" position="30,370" size="170,36" font="Regular;20" foregroundColor="#00101010" backgroundColor="#00e69405" horizontalAlignment="center" verticalAlignment="center" zPosition="3" />
		<widget name="list" position="30,415" size="1220,245" font="Regular;22" itemHeight="35" foregroundColor="#00ffffff" backgroundColor="#00101010" foregroundColorSelected="#00ffffff" backgroundColorSelected="#00505050" scrollbarMode="showOnDemand" zPosition="1" />
		<widget name="status" position="30,415" size="1220,245" font="Regular;22" foregroundColor="#00b0b0b0" backgroundColor="#00101010" horizontalAlignment="center" verticalAlignment="center" zPosition="2" />
		<widget source="key_red" render="Label" position="30,675" size="200,35" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#009f1313" horizontalAlignment="center" verticalAlignment="center" conditional="key_red" />
		<widget source="key_green" render="Label" position="240,675" size="200,35" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#001f771f" horizontalAlignment="center" verticalAlignment="center" conditional="key_green" />
		<widget source="key_yellow" render="Label" position="450,675" size="200,35" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#00a08500" horizontalAlignment="center" verticalAlignment="center" conditional="key_yellow" />
	</screen>"""

	def __init__(self, session, entry, libraryName):
		self.skin = self.buildSkin()
		Screen.__init__(self, session)
		self.initDisplay()
		self.displayData = entry[1]
		self.entry = entry
		self.libraryName = libraryName
		self.isShow = entry[1].get("type") == "show"
		self.setTitle(titleTexts.getName(entry[1]))
		self.tabs = []  # (name, callable that loads the rows)
		self.tab = 0
		self.firstTab = 0
		self.rows = []  # (text, callable for OK, entry or None)
		self.request = None
		for name in ("title", "info", "tagline", "summary", "people", "status", "tabSelected"):
			self[name] = Label("")
		for index in range(self.TABS):
			self[f"tab{index}"] = Label("")
		self["backdrop"] = Pixmap()
		self["poster"] = Pixmap()
		self["list"] = MenuList([])
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText(_("Play"))
		self["key_yellow"] = StaticText(_("Watched"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.keyOk,
			"cancel": self.keyCancel,
			"red": self.keyCancel,
			"green": self.keyPlay,
			"yellow": self.keyWatched,
			"left": lambda: self.changeTab(-1),
			"right": lambda: self.changeTab(1),
			"up": self["list"].up,
			"down": self["list"].down
		}, -1)
		self["list"].onSelectionChanged.append(self.showSelected)
		self.pictures = PictureLoader(self, self.showPicture)
		self.onLayoutFinish.append(self.start)
		self.onClose.append(self.pictures.close)

	def start(self):
		self.showTexts(self.entry[1])
		for name, kind in (("poster", "poster"), ("backdrop", "backdrop")):
			size = self[name].instance.size()
			self.pictures.add(name, self.entry[1], kind, size.width(), size.height())
		if self.isShow:
			self.load(self.loadSeasons, self.onSeasons)
		elif self.entry[1].get("type") == "season":
			self.setTabs([(self.entry[0], lambda: self.loadEpisodes(self.entry[4]))])
		else:
			self.setTabs([(_("Play"), self.getWaysToPlay), (_("Extras"), self.loadExtras), (_("Similar"), self.loadSimilar)])

	def load(self, work, onDone):
		"""The answer of the last question counts, a slow one before it does not."""
		self.request = request = object()
		self["status"].setText(_("Loading..."))
		self["status"].show()
		runInThread(work, lambda result, error: onDone(result, error) if request is self.request else None, screen=self)

	def showTexts(self, data):
		self["title"].setText(titleTexts.getName(data))
		self["info"].setText(titleTexts.getInfo(data))
		self["tagline"].setText(data.get("tagline", ""))
		self["summary"].setText(data.get("summary") or data.get("parentSummary", ""))
		self["people"].setText(titleTexts.getPeople(data))

	def showPicture(self, name, picture):
		self[name].instance.setPixmap(picture)

	# tabs

	def loadSeasons(self):
		return Singleton().getPlexInstance().getSeasonsOfShow(self.entry[4])[0]

	def onSeasons(self, seasons, error):
		seasons = [x for x in seasons or [] if x[1].get("type") in ("season", "episode")]
		if seasons and seasons[0][1].get("type") == "episode":  # the server or the settings leave the seasons out
			self.setTabs([(_("Episodes"), lambda: self.getRowsOfEpisodes(seasons))])
		elif seasons:
			unseen = [index for index, x in enumerate(seasons) if x[3] != "seen" and x[1].get("index") != "0"]
			self.setTabs([(x[0], lambda url=x[4]: self.loadEpisodes(url)) for x in seasons], unseen[0] if unseen else 0)
		else:
			self.setTabs([])
			self.showRows([], error)

	def setTabs(self, tabs, selected=0):
		self.tabs = tabs
		self.tab = selected
		if tabs:
			self.showTabs()
			self.loadTab()

	def changeTab(self, step):
		if len(self.tabs) > 1:
			self.tab = (self.tab + step) % len(self.tabs)
			self.showTabs()
			self.loadTab()

	def showTabs(self):
		if self.tab < self.firstTab:
			self.firstTab = self.tab
		elif self.tab >= self.firstTab + self.TABS:
			self.firstTab = self.tab - self.TABS + 1
		for index in range(self.TABS):
			position = self.firstTab + index
			if position < len(self.tabs):
				self[f"tab{index}"].setText(self.tabs[position][0])
				self[f"tab{index}"].show()
			else:
				self[f"tab{index}"].hide()
		self["tabSelected"].setText(self.tabs[self.tab][0])
		if self["tabSelected"].instance is not None:
			self["tabSelected"].instance.move(self[f"tab{self.tab - self.firstTab}"].instance.position())

	def loadTab(self):
		self.load(self.tabs[self.tab][1], self.showRows)

	def showRows(self, rows, error):
		self.rows = rows or []
		self["list"].setList([x[0] for x in self.rows])
		if self.rows:
			self["status"].hide()
			unseen = [index for index, x in enumerate(self.rows) if x[2] is not None and x[2][3] != "seen"] if self.isShow else []
			self["list"].moveToIndex(unseen[0] if unseen else 0)
			self.showSelected()
		else:
			self["status"].setText(str(error) if error is not None else _("There is nothing here."))
			self["status"].show()

	# rows

	def getWaysToPlay(self):
		rows = []
		offset = titleTexts.getNumber(self.entry[1], "viewOffset")
		if offset:
			rows.append((_("Resume at %s") % self.getTime(offset // 1000), lambda: self.play([self.entry], 0, self.libraryName, resume=True), self.entry))
		rows.append((_("Play from the beginning"), lambda: self.play([self.entry], 0, self.libraryName), self.entry))
		return rows

	def getTime(self, seconds):
		return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"

	def loadEpisodes(self, url):
		return self.getRowsOfEpisodes(Singleton().getPlexInstance().getEpisodesOfSeason(url)[0])

	def getRowsOfEpisodes(self, episodes):
		return [(f"{titleTexts.getState(entry) or '  '}  {entry[0]}", lambda index=index: self.playEpisode(episodes, index), entry) for index, entry in enumerate(episodes)]

	def playEpisode(self, episodes, index):
		if episodes[index][3] == "started":
			answers = [(_("Resume at %s") % self.getTime(titleTexts.getNumber(episodes[index][1], "viewOffset") // 1000), True), (_("Play from the beginning"), False)]
			self.session.openWithCallback(lambda choice: choice and self.play(episodes, index, "shows", resume=choice[1]), ChoiceBox, title=episodes[index][0], list=answers)
		else:
			self.play(episodes, index, "shows")

	def loadExtras(self):
		plexInstance = Singleton().getPlexInstance()
		data = self.entry[1]
		url = f"{plexInstance.http}://{data['server']}/library/metadata/{data['ratingKey']}"
		options = plexInstance.getMediaOptionsToPlay(data["ratingKey"], url, False, myType="Video", loadExtraData=True)[1]
		return [(x[1] or _("Trailer"), lambda extra=x: self.playExtra(extra), None) for x in options]

	def playExtra(self, extra):
		plexInstance = Singleton().getPlexInstance()
		server = self.entry[1]["server"]
		url = extra[0] if extra[0].startswith("http") else f"{plexInstance.http}://{server}{extra[0]}"

		def onTitle(library, error):
			if library and library[0]:
				self["status"].hide()
				self.play(library[0], 0, "Mixed", extra=(extra[5], url))
			else:
				self.session.open(MessageBox, str(error or plexInstance.getLastErrorMessage()), MessageBox.TYPE_ERROR)

		self.load(lambda: plexInstance.getMoviesFromSection(f"{plexInstance.http}://{server}/library/metadata/{extra[5]}"), onTitle)

	def loadSimilar(self):
		plexInstance = Singleton().getPlexInstance()
		data = self.entry[1]
		titles = plexInstance.getMixedContentFromSection(f"{plexInstance.http}://{data['server']}/library/metadata/{data['ratingKey']}/similar?count=30")[0]
		return [(f"{x[0]} ({x[1]['year']})" if x[1].get("year") else x[0], lambda entry=x: self.session.open(DPS_TitleDetails, entry, self.libraryName), x) for x in titles]

	# keys

	def getSelected(self):
		index = self["list"].getSelectedIndex()
		return self.rows[index] if self.rows and index is not None and index < len(self.rows) else None

	def showSelected(self):
		"""Of an episode its own texts, the page around it stays the one of the show."""
		row = self.getSelected()
		if row is not None and row[2] is not None and row[2][1].get("type") == "episode":
			data = row[2][1]
			self["info"].setText(titleTexts.getInfo(data))
			self["tagline"].setText(data.get("title", ""))
			self["summary"].setText(data.get("summary", ""))

	def keyOk(self):
		row = self.getSelected()
		if row is not None:
			row[1]()

	def keyPlay(self):
		if self.isShow or self.entry[1].get("tagType") != "Video":
			self.keyOk()
		else:
			self.play([self.entry], 0, self.libraryName, resume=titleTexts.getNumber(self.entry[1], "viewOffset") > 0)

	def keyWatched(self):
		row = self.getSelected()
		if row is not None and row[2] is not None and row[2] is not self.entry and row[2][1].get("type") == "episode":
			index = self["list"].getSelectedIndex()
			entry = self.setWatched(row[2], row[2][3] != "seen")
			self.rows[index] = (f"{titleTexts.getState(entry) or '  '}  {entry[0]}", row[1], entry)
			self["list"].setList([x[0] for x in self.rows])
			self["list"].moveToIndex(index)
		elif self.entry[2]:
			self.entry = self.setWatched(self.entry, self.entry[3] != "seen")
			if self.tabs:
				self.loadTab()

	def afterPlayer(self):
		if self.entry[1].get("tagType") == "Video":
			self.load(lambda: self.fetchState(self.entry), self.onStateFetched)
		elif self.tabs:
			self.loadTab()

	def onStateFetched(self, entry, error):
		self.entry = entry or self.entry
		self.loadTab()

	def keyCancel(self):
		self.close(self.entry)
