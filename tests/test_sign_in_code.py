# -*- coding: utf-8 -*-
"""Signing in with the code of plex.tv/link, and the identity of the receiver."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex import DP_SignIn  # noqa: E402
from DreamPlex.DPH_Common import getUUID  # noqa: E402

PlexTvPin = DP_SignIn.PlexTvPin
PIN = {"id": 5, "code": "ab3d", "expiresIn": 900}


class Pin(PlexTvPin):
	def __init__(self):
		PlexTvPin.__init__(self)
		self.answers, self.asked = {"/api/v2/pins": PIN, "/api/v2/pins/5": {"authToken": None}, "/api/v2/user": {"id": "7", "username": "", "email": "a@b"}}, []

	def ask(self, path, method="GET", token=None):
		self.asked.append((method, path, token))
		return self.answers[path]


class Label(object):
	def __init__(self, text=""):
		self.text = text

	def setText(self, text):
		self.text = text


class Screen(DP_SignIn.DPS_SignIn):
	def __init__(self):
		self.widgets, self.closed, self.pin = {"code": Label(), "status": Label(), "qrcode": Label()}, [], Pin()
		self.createPin = Pin
		self.timer = type("timer", (), {"start": lambda *x: None, "stop": lambda *x: None})()

	def __getitem__(self, name):
		return self.widgets[name]

	def close(self, *args):
		self.closed.append(args)


class TestTheCode(unittest.TestCase):
	def setUp(self):
		self.threads = []
		for name, value in (("runInThread", lambda work, onDone, screen=None: self.threads.append((work, onDone))), ("PlexTvPin", Pin)):
			self.addCleanup(setattr, DP_SignIn, name, getattr(DP_SignIn, name))
			setattr(DP_SignIn, name, value)
		self.screen = Screen()
		self.screen.requestCode()

	def answer(self):
		work, onDone = self.threads.pop(0)
		try:
			onDone(work(), None)
		except OSError as error:
			onDone(None, error)

	def testSignedIn(self):
		self.answer()
		self.assertEqual(self.screen["code"].text, "AB3D")
		self.screen.askForAccount()
		self.answer()
		self.assertEqual(self.screen.closed, [])
		self.screen.pin.answers["/api/v2/pins/5"] = {"authToken": "secret"}
		self.screen.askForAccount()
		self.answer()
		self.assertEqual(self.screen.closed, [({"token": "secret", "username": "a@b", "id": 7},)])
		self.assertEqual(self.screen.pin.asked[-1], ("GET", "/api/v2/user", "secret"))

	def testTheQRCodeFollowsTheCode(self):
		self.addCleanup(setattr, DP_SignIn, "QRCode", DP_SignIn.QRCode)
		DP_SignIn.QRCode = Label
		self.answer()
		self.assertEqual(self.screen["qrcode"].text, "https://plex.tv/link?pin=AB3D")
		self.screen.requestCode()
		self.assertEqual(self.screen["qrcode"].text, "")

	def testAnImageWithoutQRCodes(self):
		self.addCleanup(setattr, DP_SignIn, "QRCode", DP_SignIn.QRCode)
		DP_SignIn.QRCode = None
		del self.screen.widgets["qrcode"]
		self.answer()
		self.assertEqual(self.screen["code"].text, "AB3D")

	def testANewCodeWhenTheOldOneIsOver(self):
		self.answer()
		old = self.screen.pin
		old.validUntil = 0
		self.screen.askForAccount()
		self.assertIsNot(self.screen.pin, old)
		self.answer()
		self.assertEqual(self.screen["code"].text, "AB3D")

	def testTheAnswerToAnOldCodeIsDropped(self):
		self.screen.requestCode()
		self.answer()
		self.assertEqual(self.screen["code"].text, "")

	def testOutOfReach(self):
		def fail(path, **kwargs):
			raise OSError("timed out")
		self.screen.pin.ask = fail
		self.answer()
		self.assertIn("timed out", self.screen["status"].text)
		self.assertEqual(self.screen.closed, [])


class TestTheReceiver(unittest.TestCase):
	def testItKeepsItsIdentity(self):
		item = helpers.get_config().plugins.dreamplex.clientIdentifier
		self.addCleanup(setattr, item, "value", item.value)
		item.value = ""
		first = getUUID()
		self.assertEqual(len(first), 36)
		self.assertEqual((getUUID(), item.value), (first, first))


if __name__ == "__main__":
	unittest.main()
