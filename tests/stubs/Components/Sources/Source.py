# -*- coding: utf-8 -*-
"""Stub of enigma2's Components.Sources.Source."""


class Source(object):
	CHANGED_SPECIFIC = 3

	def __init__(self):
		self.changes = []

	def changed(self, what):
		self.changes.append(what)
