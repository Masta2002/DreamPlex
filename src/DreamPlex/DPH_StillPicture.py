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
from ctypes import CDLL, c_char_p

from enigma import eWidget, eServiceReference, iPlayableService, eTimer
from Components.Renderer.Renderer import Renderer
from Components.ServiceEventTracker import ServiceEventTracker, InfoBarBase
from Components.config import config

from .__common__ import printl2 as printl


class Showiframe:
	"""The pictures of a mpeg1 video on the video layer, by libshowiframe."""

	LIBRARY = "libshowiframe.so.0"
	NAMES = (("showSinglePic", "finishShowSinglePic"), ("_Z13showSinglePicPKc", "_Z19finishShowSinglePicv"))

	def __init__(self):
		self.show = None
		self.finish = None
		try:
			library = CDLL(self.LIBRARY)
			names = next(x for x in self.NAMES if hasattr(library, x[0]))
			self.show = getattr(library, names[0])
			self.show.argtypes = [c_char_p]
			self.finish = getattr(library, names[1])
		except (OSError, StopIteration, AttributeError) as ex:
			printl(f"no backdrop videos on this receiver: {ex!r}", self, "W")

	def showStillpicture(self, pic):
		if self.show is not None:
			self.show(pic if isinstance(pic, bytes) else pic.encode())

	def finishStillPicture(self):
		if self.finish is not None:
			self.finish()


class eStillPicture(eWidget):
	def __init__(self, parent):
		eWidget.__init__(self, parent)
		self.setTransparent(True)

	def setText(self):
		pass


class StillPicture(Renderer, InfoBarBase):
	GUI_WIDGET = eStillPicture

	element = False

	stillpicture = ""
	stillpictureDefault = ""
	isLoop = False
	session = None
	poll_timer = None

	def __init__(self, session):
		Renderer.__init__(self)

		self.showiframe = Showiframe()
		self.session = session
		self.poll_timer = eTimer()
		self.poll_timer.callback.append(self.poll)

	def addEventTracker(self):
		if self.session is not None and self.session.nav is not None:
			self.session.nav.event.append(self.event)
		else:
			printl("ARGGHHHH!!! self.session is not None and self.session.nav is not None", self, "E")

	def removeEventTracker(self):
		if self.session is not None and self.session.nav is not None:
			self.session.nav.event.remove(self.event)
		else:
			printl("ARGGHHHH!!! self.session is not None and self.session.nav is not None", self, "E")

	def event(self, myType):
		if myType == iPlayableService.evEOF:
			self.__evEOF()

	def poll(self):
		if self.session is not None and self.session.nav is not None:
			service = self.session.nav.getCurrentService()
			seek = service and service.seek()
			if seek is not None:
				seek.getPlayPosition()
		else:
			printl("ARGGHHHH!!! self.session is not None and self.session.nav is not None", self, "E")

	def pollStart(self):
		self.addEventTracker()
		self.poll_timer.start(500)

	def pollStop(self):
		self.removeEventTracker()
		self.poll_timer.stop()

	def __evEOF(self):
		if self.session is not None and self.session.nav is not None:
			service = self.session.nav.getCurrentService()

			# FIXME check sh4
			nosh = True  # platform != 'sh4'
			if nosh and service and service.seek():
				service.seek().seekTo(0)
			else:
				self.session.nav.playService(eServiceReference(4097, 0, self.getStillpicture()), forceRestart=True)
		else:
			printl("ARGGHHHH!!! self.session is not None and self.session.nav is not None", self, "E")

	def elementExists(self):
		return self.element

	def getStillpicture(self):
		return self.stillpicture

	def getStillpictureDefault(self):
		return self.stillpictureDefault

	def setStillPicture(self, value, default=False, refresh=True, isLoop=False):
		if default is True:
			self.stillpictureDefault = f"{config.plugins.dreamplex.mediafolderpath.value}/bootlogo.m1v"

		if self.stillpicture != value:
			self.stillpicture = value
			self.isLoop = isLoop
			if refresh is True:
				self.changed()

	def setStillPictureToDefault(self):
		if self.stillpicture != self.stillpictureDefault:
			self.stillpicture = self.stillpictureDefault
			self.changed()

	def postWidgetCreate(self, instance):
		self.sequence = None

		if self.skinAttributes is not None:
			self.element = True
			for (attrib, value) in self.skinAttributes:
				if attrib == "text":
					self.setStillPicture(value, True, False)

	def showStillPicture(self):
		if self.elementExists():
			try:
				if self.isLoop is False:
					self.showiframe.showStillpicture(self.getStillpicture())
				elif self.isLoop is True:
					if self.session is not None and self.session.nav is not None:
						printl(f"loop: {self.getStillpicture()}", self)
						ServiceEventTracker.setActiveInfoBar(self, None, None)
						self.session.nav.playService(eServiceReference(4097, 0, self.getStillpicture()))
						self.pollStart()
					else:
						printl("ARGGHHHH!!! self.session is not None and self.session.nav is not None", self, "E")
			except Exception as ex:
				printl(f"Exception({type(ex)}): {ex}", self, "E")

	def finishStillPicture(self):
		if self.elementExists():
			try:
				if self.isLoop is False:
					self.showiframe.finishStillPicture()
				elif self.isLoop is True:
					self.pollStop()
					if self.session is not None and self.session.nav is not None:
						self.session.nav.stopService()
						ServiceEventTracker.popActiveInfoBar()
					else:
						printl("ARGGHHHH!!! self.session is not None and self.session.nav is None", self, "E")
			except Exception as ex:
				printl(f"Exception({type(ex)}): {ex}", self, "E")

	def onShow(self):
		self.showStillPicture()

	def onHide(self):
		# We could close the still picutre here, but keep it open for a neatless expereience
		pass

	def changed(self):
		self.showStillPicture()
