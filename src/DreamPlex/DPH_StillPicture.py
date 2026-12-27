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
from ctypes import c_char_p, CDLL

from enigma import eWidget

from Components.Renderer.Renderer import Renderer

from .DPH_Common import printl2 as printl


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
			for x in range(2):  # the decoder shows a picture when the next one comes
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


class StillPicture(Renderer):
	GUI_WIDGET = eStillPicture

	element = False
	stillpicture = ""

	def __init__(self, session):
		Renderer.__init__(self)
		self.showiframe = Showiframe()

	def elementExists(self):
		return self.element

	def getStillpicture(self):
		return self.stillpicture

	def setStillPicture(self, value):
		if self.stillpicture != value:
			self.stillpicture = value
			self.changed()

	def postWidgetCreate(self, instance):
		self.element = bool(self.skinAttributes)

	def showStillPicture(self):
		if self.elementExists() and self.getStillpicture():
			try:
				self.showiframe.showStillpicture(self.getStillpicture())
			except Exception as ex:
				printl(f"Exception({type(ex)}): {ex}", self, "E")

	def finishStillPicture(self):
		if self.elementExists():
			try:
				self.showiframe.finishStillPicture()
			except Exception as ex:
				printl(f"Exception({type(ex)}): {ex}", self, "E")

	def onShow(self):
		self.showStillPicture()

	def onHide(self):
		"""It stays, so that nothing flickers from one title to the next."""

	def changed(self, *args):
		self.showStillPicture()
