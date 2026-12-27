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
from datetime import date, timedelta
from json import loads
from time import localtime, strftime, time
from urllib.parse import quote

from enigma import eTimer

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Screens.Screen import Screen

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_SkinLook import skinLook
from .DPH_Common import printl2 as printl, runInThread


class PlexChannels:
	"""
	The free TV channels that Plex itself streams to everybody with an account.
	They belong to no server. What is encrypted is left out, no receiver could
	play it. All of the requests wait for an answer: never on the main loop.
	"""

	ADDRESS = "https://epg.provider.plex.tv"
	ALL = "/lineups/plex/channels"

	def __init__(self, plexInstance):
		self.plex = plexInstance
		self.token = plexInstance.createExtras().getAccountToken()

	def ask(self, path):
		"""@return: dict, an empty one if there is no answer. Then the library has the reason"""
		self.plex.lastError = None
		answer = self.plex.doRequest(f"{self.ADDRESS}{path}", extraHeaders={"X-Plex-Token": self.token, "Accept": "application/json"})
		try:
			answer = loads(answer) if answer else {}
		except ValueError as e:
			printl(f"no json from {path}: {e}", self, "W")
			answer = {}
		return answer if isinstance(answer, dict) else {}

	def getGroups(self):
		"""@return: list of (name, path of its channels)"""
		groups = [(_("All channels"), self.ALL)]
		for feature in self.ask("/").get("MediaProvider", {}).get("Feature") or []:
			promoted, genres = ([(x["title"], x["key"]) for x in feature.get(name) or [] if x.get("title") and x.get("key")] for name in ("PromotedGridChannelFilter", "GridChannelFilter"))
			groups = promoted + groups + sorted(genres, key=lambda x: x[0].casefold())
		return groups

	def getChannels(self, path):
		"""@return: list of dict with name, guide (its key) and stream (path)"""
		channels = []
		for channel in self.ask(path).get("MediaContainer", {}).get("Channel") or []:
			media = channel.get("Media") or []
			parts = [y["key"] for x in media if not x.get("drm") for y in x.get("Part") or [] if y.get("key") and not y.get("drm")]
			if parts and channel.get("title"):
				channels.append({"name": channel["title"], "guide": channel.get("gridKey") or "", "stream": parts[0], "summary": channel.get("summary") or ""})
		return sorted(channels, key=lambda x: x["name"].casefold())

	def getUrl(self, channel):
		return f"{self.ADDRESS}{channel['stream']}?X-Plex-Token={self.token}"

	def readDay(self, channel, day):
		"""@return: list of (begin, end, title, text)"""
		shows = []
		for entry in self.ask(f"/grid?channelGridKey={quote(channel['guide'], safe='')}&date={day.isoformat()}").get("MediaContainer", {}).get("Metadata") or []:
			title = ": ".join(x for x in (entry.get("grandparentTitle"), entry.get("title")) if x)
			shows += [(int(x["beginsAt"]), int(x["endsAt"]), title, entry.get("summary") or "") for x in entry.get("Media") or [] if x.get("beginsAt") and x.get("endsAt")]
		return shows

	def getGuide(self, channel, now=None):
		"""
		The day of the guide begins at another time than ours, so the ones
		beside it are asked if something is missing.
		@return: what runs now and what comes, by time
		"""
		now, shows = now or time(), []
		if channel["guide"]:
			today = date.fromtimestamp(now)
			shows = self.readDay(channel, today)
			if not any(x[0] <= now < x[1] for x in shows):
				shows += self.readDay(channel, today - timedelta(1))
			if not any(x[0] > now for x in shows):
				shows += self.readDay(channel, today + timedelta(1))
		return sorted({x for x in shows if x[1] > now})


class DPS_PlexChannels(ShowsKeys, Screen):
	"""
	The groups of the channels, and the channels of a group with what is on.

	For skinners: "Title", "key_red" (StaticText), "menu" (list), "status"
	(Label, says why the list is empty), "name" and "guide" (Label, of the
	selected channel).
	"""

	ALLOW_SUSPEND = True  # OpenViX: else the power key does nothing in here
	WAIT = 400  # ms, the guide is asked when the cursor rests
	SHOWN = 6  # of the guide
	KEEP = 300  # seconds

	def buildSkin(self):
		skinLook.read()
		look = f'foregroundColor="{skinLook.grey}" backgroundColor="{skinLook.background}" transparent="1"'
		return skinLook.build("DPS_PlexChannels", f"""<widget name="menu" position="30,70" size="560,595" font="{skinLook.font};24" {look} itemHeight="35" foregroundColorSelected="#00ffffff" backgroundColorSelected="{skinLook.selected}" scrollbarMode="showOnDemand" />
		<widget name="status" position="30,70" size="1220,595" font="{skinLook.font};24" {look} halign="center" valign="center" zPosition="1" />
		<widget name="name" position="630,70" size="620,40" font="{skinLook.font};28" foregroundColor="#00ffffff" backgroundColor="{skinLook.background}" transparent="1" />
		<widget name="guide" position="630,120" size="620,545" font="{skinLook.font};22" {look} />""", ("red", ))

	def __init__(self, session, plexInstance):
		self.skin = self.buildSkin()
		Screen.__init__(self, session)
		self.initKeys()
		self.channels = PlexChannels(plexInstance)
		self.plexInstance = plexInstance
		self.rows = []  # groups (name, path), or the channels of one
		self.groups = []
		self.groupIndex = None  # None: the groups are shown
		self.guides = {}  # key of the guide: when it was read, shows
		self.wanted = None  # the request whose answer is waited for
		self["menu"] = MenuList([])
		self["menu"].onSelectionChanged.append(self.onMoved)
		self["status"] = Label("")
		self["name"] = Label("")
		self["guide"] = Label("")
		self["key_red"] = StaticText(_("Close"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.keyOk,
			"cancel": self.keyCancel,
			"red": self.close
		}, -1)
		self.guideTimer = eTimer()
		self.guideTimer.callback.append(self.readGuide)
		self.onClose.append(self.guideTimer.stop)
		self.onFirstExecBegin.append(self.openGroups)

	def openGroups(self):
		self.load(_("Plex channels"), self.channels.getGroups, self.onGroups)

	def load(self, title, work, onDone):
		self.wanted = request = object()

		def onAnswer(rows, error):
			if request is self.wanted:
				onDone(rows or [])
				if not rows:
					self["status"].setText(str(error or self.plexInstance.getLastErrorMessage() or _("There is nothing here.")))

		self.setTitle(title)
		self.showRows([])
		self["status"].setText(_("Loading..."))
		runInThread(work, onAnswer, screen=self)

	def showRows(self, rows, index=0):
		self.rows = rows
		self["status"].setText("")
		self["menu"].setList([x["name"] if isinstance(x, dict) else x[0] for x in rows])
		if rows:
			self["menu"].moveToIndex(index)
		self.onMoved()

	def onGroups(self, groups):
		self.groups = groups
		self.showRows(groups)

	def getChannel(self):
		index = self["menu"].getSelectedIndex() if self.rows else 0
		return self.rows[index] if self.groupIndex is not None and index < len(self.rows) else None

	def onMoved(self):
		self.guideTimer.stop()
		channel = self.getChannel()
		self["name"].setText(channel["name"] if channel else "")
		self["guide"].setText("")
		if channel:
			if time() - self.guides.get(channel["guide"], (0, ))[0] < self.KEEP:
				self.showGuide(channel)
			else:
				self.guideTimer.start(self.WAIT, True)

	def readGuide(self):
		channel = self.getChannel()

		def onGuide(shows, error):
			self.guides[channel["guide"]] = (time(), shows or [])
			if channel is self.getChannel():
				self.showGuide(channel)

		if channel:
			runInThread(lambda: self.channels.getGuide(channel), onGuide, screen=self)

	def showGuide(self, channel):
		shows = [x for x in self.guides[channel["guide"]][1] if x[1] > time()][:self.SHOWN]
		lines = [f"{strftime('%H:%M', localtime(begin))}  {title}" for begin, x, title, text in shows]
		if shows and shows[0][0] <= time() and shows[0][3]:
			lines.insert(1, f"\n{shows[0][3]}\n")
		self["guide"].setText("\n".join(lines) or channel["summary"])

	def keyOk(self):
		if self.rows:
			index = self["menu"].getSelectedIndex()
			if self.groupIndex is None:
				name, path = self.rows[index]
				self.groupIndex = index
				self.load(name, lambda: self.channels.getChannels(path), self.showRows)
			else:
				from .DP_ChannelPlayer import DPS_ChannelPlayer  # loads the whole info bar of enigma2, so only when something is played
				self.session.openWithCallback(self.onPlayerClosed, DPS_ChannelPlayer, self.channels, self.rows, index)

	def onPlayerClosed(self, index=None):
		if index is not None:
			self["menu"].moveToIndex(index)

	def keyCancel(self):
		if self.groupIndex is None:
			self.close()
		else:
			index, self.groupIndex, self.wanted = self.groupIndex, None, None
			self.setTitle(_("Plex channels"))
			self.showRows(self.groups, index)
