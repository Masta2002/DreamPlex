# -*- coding: utf-8 -*-
"""Stub of enigma2's Components.Label."""


class Label(object):
	def __init__(self, text=""):
		self.text, self.visible = text, True

	def setText(self, text):
		self.text = text

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False


class MultiColorLabel(object):
	def __init__(self, *args, **kwargs):
		self.visible, self.color = True, 0

	def setText(self, text):
		self.text = text

	def setForegroundColorNum(self, number):
		self.color = number

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False
