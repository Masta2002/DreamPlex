"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Some of the code is from other plugins:
all credits to the coders :-)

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
from os.path import join
from random import choice, randint
from time import localtime, strftime

from enigma import eActionMap, ePoint, eTimer, getDesktop

from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Screens import Standby  # the module: inStandby changes while the box runs
from Screens.Screen import Screen
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

from .DPH_Common import printl2 as printl


class DPS_ScreenSaver(Screen):
	"""
	The logo, the clock and the date go slowly over a black screen. It has no
	keys, the first one that is pressed ends it, see ScreenSaver.

	For skinners: "logo" (Pixmap), "clock" and "date" (Label) are moved
	together, the position of the skin is the place inside this block.
	"""

	INTERVAL = 200  # ms
	WIDTH, HEIGHT = 420, 200  # of the block, for a screen of 1280x720

	def __init__(self, session):
		size = getDesktop(0).size()
		self.factor = size.height() / 720
		self.skin = self.buildSkin(size.width(), size.height())
		Screen.__init__(self, session)
		self["logo"] = Pixmap()
		self["clock"] = Label("")
		self["date"] = Label("")
		margin = int(20 * self.factor)  # a television may cut the edge off
		self.limits = [(margin, max(margin, int(whole - margin - part * self.factor))) for whole, part in ((size.width(), self.WIDTH), (size.height(), self.HEIGHT))]
		self.place = [randint(*x) for x in self.limits]
		step = max(1, round(4 * self.factor))
		self.steps = [choice((-step, step)) for x in self.limits]
		self.offsets = {}
		self.timer = eTimer()
		self.timer.callback.append(self.moveOn)
		self.onLayoutFinish.append(self.start)
		self.onClose.append(self.timer.stop)

	def buildSkin(self, width, height):
		logo = join(resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex"), "plugin.png")

		def getBox(*values):
			left, top, wide, high = (int(x * self.factor) for x in values)
			return f'position="{left},{top}" size="{wide},{high}"'

		return f"""
	<screen name="DPS_ScreenSaver" position="0,0" size="{width},{height}" zPosition="15" flags="wfNoBorder" backgroundColor="#00000000" resolution="{width},{height}">
		<widget name="logo" pixmap="{logo}" {getBox(0, 0, 200, 80)} scale="1" alphatest="blend" zPosition="1" />
		<widget name="clock" {getBox(0, 90, 420, 62)} font="Regular;{int(46 * self.factor)}" foregroundColor="#00b0b0b0" backgroundColor="#00000000" transparent="1" valign="center" noWrap="1" zPosition="1" />
		<widget name="date" {getBox(0, 156, 420, 40)} font="Regular;{int(24 * self.factor)}" foregroundColor="#00808080" backgroundColor="#00000000" transparent="1" valign="center" noWrap="1" zPosition="1" />
	</screen>"""

	def start(self):
		for name in ("logo", "clock", "date"):
			position = self[name].instance.position()
			self.offsets[name] = position.x(), position.y()
		self.showAll()
		self.timer.start(self.INTERVAL)

	def showAll(self):
		now = localtime()
		self["clock"].setText(strftime(config.usage.time.short.value, now))
		self["date"].setText(strftime(config.usage.date.full.value, now))
		for name, (left, top) in self.offsets.items():
			self[name].instance.move(ePoint(self.place[0] + left, self.place[1] + top))

	def moveOn(self):
		"""It turns back at the edges."""
		for index, (first, last) in enumerate(self.limits):
			self.place[index] = min(max(self.place[index] + self.steps[index], first), last)
			if self.place[index] in (first, last):
				self.steps[index] = -self.steps[index]
		self.showAll()


class ScreenSaver:
	"""
	Watches all screens of DreamPlex from the main menu on. After some minutes
	without a key it hides them, if live TV runs behind them, or shows
	DPS_ScreenSaver. The first key only ends that. Never while something is
	played or a photo is shown.
	"""

	PLAYERS = ("DP_Player", "DPS_Photo", "DPS_YouTubePlayer")
	FIRST = -0x7FFFFFFF  # before all other keys

	def __init__(self, owner):
		"""@param owner: the main menu, it is below all the others"""
		self.owner, self.session = owner, owner.session
		self.dialog = self.top = None
		self.hidden = []
		self.swallow = False
		self.timer = eTimer()
		self.timer.callback.append(self.onTimeout)
		self.watchTimer = eTimer()
		self.watchTimer.callback.append(self.watch)
		eActionMap.getInstance().bindAction("", self.FIRST, self.onKey)
		owner.onClose.append(self.close)
		self.wait()

	def close(self):
		eActionMap.getInstance().unbindAction("", self.onKey)
		self.end()
		for timer in (self.timer, self.watchTimer):
			timer.stop()
			timer.callback.clear()  # else they and this keep each other for the garbage collector, see PictureLoader.close()

	def wait(self):
		self.timer.stop()
		minutes = int(config.plugins.dreamplex.screenSaver.value)
		self.timer.start(max(1, minutes) * 60000, True)  # switched off: it looks again, the setting can change

	def isActive(self):
		return self.dialog is not None or bool(self.hidden)

	def onKey(self, key, flag):
		isTaken = 0
		if Standby.inStandby:  # this key wakes the box
			if self.isActive():
				self.end()
			self.swallow = False
		elif self.isActive():
			self.end()
			self.swallow = flag != 1
			isTaken = 1
		elif self.swallow:  # the same key, still held or let go
			self.swallow = flag != 1
			isTaken = 1
		else:
			self.wait()
		return isTaken

	def getScreens(self):
		"""@return: those of DreamPlex, none while something is played"""
		screens = [x[0] for x in self.session.dialog_stack] + [self.session.current_dialog]
		screens = screens[screens.index(self.owner):] if self.owner in screens else []
		names = {x.__name__ for screen in screens for x in type(screen).__mro__}
		return [] if names.intersection(self.PLAYERS) else screens

	def isLiveTv(self):
		service = self.session.nav.getCurrentlyPlayingServiceReference()
		return service is not None and service.toString().startswith("1:0:")

	def onTimeout(self):
		screens = self.getScreens()
		if config.plugins.dreamplex.screenSaver.value == "0" or Standby.inStandby or not screens:
			self.wait()
		else:
			printl("nobody is there", self, "D")
			self.top = self.session.current_dialog
			if config.plugins.dreamplex.screenSaverMode.value == "hide" and self.isLiveTv():
				self.hidden = [x for x in screens if x.shown]
				for screen in self.hidden:
					screen.hide()
			else:
				self.dialog = self.session.instantiateDialog(DPS_ScreenSaver)
				self.dialog.show()
			self.watchTimer.start(1000)

	def watch(self):
		"""A message came up or the app on the phone has started a film."""
		if self.session.current_dialog is not self.top:
			self.end()

	def end(self):
		self.watchTimer.stop()
		if self.dialog is not None:
			self.session.deleteDialog(self.dialog)
			self.dialog = None
		stack = self.session.dialog_stack
		for screen in self.hidden:
			if screen is self.session.current_dialog:
				screen.show()
			else:  # enigma2 shows it when it is on top again
				for index, (below, isShown) in enumerate(stack):
					if below is screen:
						stack[index] = screen, True
		self.hidden = []
		self.wait()
