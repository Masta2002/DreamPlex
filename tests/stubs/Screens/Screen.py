# -*- coding: utf-8 -*-
"""Stub of enigma2's Screens.Screen."""


class _Methods(list):
	"""enigma2 calls only methods there, all else goes to exec() and is a crash."""

	def append(self, method):
		if not hasattr(method, "__self__"):
			raise TypeError("exec() arg 1 must be a string, bytes or code object")
		list.append(self, method)


class Screen(object):
	def __init__(self, session=None, *args, **kwargs):
		self.session = session
		self.onLayoutFinish = _Methods()
		self.onFirstExecBegin = []
		self.onClose = []

	def close(self, *args):
		pass

	def setTitle(self, title):
		self.titleText = title

	def getTitle(self):
		return getattr(self, "titleText", "")


class ScreenSummary(Screen):
	def __init__(self, session, parent):
		Screen.__init__(self, session)
		self.parent = parent
