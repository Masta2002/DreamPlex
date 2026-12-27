# -*- coding: utf-8 -*-
"""Name and password entered on a page of the receiver: who gets in, and what comes of it."""
import unittest
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

try:
	from tests import helpers, mediabrowsermock
except ImportError:  # direct invocation from the tests directory
	import helpers
	import mediabrowsermock

helpers.setup_environment()

import DreamPlex.DP_Server as server
import DreamPlex.DP_WebSignIn as web
from DreamPlex.DP_Config import initServerEntryConfig
from DreamPlex.DP_Libraries import libraries


class _Case(unittest.TestCase):

	def open(self, page):
		for patch in (mock.patch.object(page, "PORT", 0), mock.patch.object(web, "getMyIp", return_value="127.0.0.1")):
			patch.start()
			self.addCleanup(patch.stop)
		self.page = page
		self.addCleanup(page.closePage)
		page.request()
		return page

	def send(self, **values):
		with urlopen(self.page.address, data=urlencode({"code": self.page.code, **values}).encode(), timeout=5) as response:
			return response.read().decode()

	def read(self, url):
		with urlopen(url, timeout=5) as response:
			return response.read().decode(), response.headers


class TestThePage(_Case):

	def setUp(self):
		self.asked = []
		self.open(web.WebSignIn(None, "<Den>"))
		self.page.getAccountFor = self.answer

	def answer(self, name, password):
		self.asked.append((name, password))
		return {"username": name} if password == "right & ü" else None

	def test_name_and_password(self):
		text, headers = self.read(self.page.getLink())
		self.assertIn(f'value="{self.page.code}"', text)
		self.assertIn("&lt;Den&gt;", text)
		self.assertEqual((headers["Cache-Control"], headers["X-Frame-Options"]), ("no-store", "DENY"))
		self.assertIsNone(self.page.getAccount())
		text = self.send(name='Ann"', password="wrong one")
		self.assertIn("Ann&quot;", text)
		self.assertNotIn("wrong one", text)
		self.assertIn("does not take", text)
		self.assertIn("Signed in as Ann.", self.send(name=" Ann ", password="right & ü"))
		self.assertEqual(self.page.getAccount(), {"username": "Ann"})
		self.assertEqual(self.asked, [('Ann"', "wrong one"), ("Ann", "right & ü")])
		self.send(name="Bob", password="right & ü")  # only one time
		self.assertEqual(self.page.getAccount(), {"username": "Ann"})

	def test_only_with_the_code_and_not_for_ever(self):
		wrong = "000000" if self.page.code != "000000" else "111111"
		for x in range(self.page.TRIES):
			self.assertIn("code is wrong", self.send(code=wrong, name="Ann", password="right & ü"))
		self.assertIn("no longer valid", self.send(name="Ann", password="right & ü"))
		self.assertEqual(self.asked, [])
		with self.assertRaisesRegex(web.SignInError, "Too many"):
			self.page.getAccount()

	def test_not_when_the_time_is_over(self):
		self.page.validUntil = 0
		self.assertIn("no longer valid", self.send(name="Ann", password="right & ü"))
		self.assertEqual(self.asked, [])

	def test_the_name_is_needed(self):
		self.assertIn("name is missing", self.send(name=" ", password="x"))

	def test_nothing_else_is_answered(self):
		for url, data, status in ((f"{self.page.address}/etc/passwd", None, 404), (self.page.address, b"x" * (self.page.LIMIT + 1), 400)):
			with self.assertRaises((HTTPError, OSError)) as caught:
				urlopen(url, data=data, timeout=5)
			if isinstance(caught.exception, HTTPError):
				self.assertEqual(caught.exception.code, status)

	def test_only_the_local_network(self):
		for address, isAllowed in (("192.168.1.5", True), ("127.0.0.1", True), ("93.184.216.34", False), ("2606:2800::1", False)):
			handler = web.PageHandler.__new__(web.PageHandler)
			handler.client_address = address, 1
			self.assertEqual(handler.isAllowed(), isAllowed, address)

	def test_it_is_gone_with_the_screen(self):
		address = self.page.address
		self.page.closePage()
		with self.assertRaises(OSError):
			urlopen(address, timeout=2)
		page = web.WebSignIn(None, "")
		page.closePage()  # before the thread has opened it
		page.request()
		self.assertIsNone(page.httpd)


class TestTheServers(_Case):

	def library(self, kind):
		self.server = mediabrowsermock.MediaBrowserMock()
		self.addCleanup(self.server.close)
		settings = initServerEntryConfig()
		self.addCleanup(server.config.plugins.dreamplex.Entries.remove, settings)
		for name, value in (("serverKind", kind), ("ip", [127, 0, 0, 1]), ("port", self.server.port), ("userName", "Old"), ("userPassword", "old one")):
			getattr(settings, name).value = value
		return libraries.create(settings), settings

	def test_jellyfin_and_emby(self):
		for kind, path in (("jellyfin", ""), ("emby", "/emby")):
			library, settings = self.library(kind)
			self.server.post(f"{path}/Users/AuthenticateByName", lambda request: {"AccessToken": "tok", "User": {"Id": "u1", "Name": "Ann"}} if request["body"] == {"Username": "ann", "Pw": "right"} else 401)
			self.open(web.WebSignIn(library, "Den"))
			self.assertIn("does not take", self.send(name="ann", password="wrong"))
			self.assertIsNone(self.page.getAccount())
			self.assertIn("Signed in as ann.", self.send(name="ann", password="right"))
			self.assertEqual((settings.userName.value, settings.userToken.value), ("ann", "tok"))
			self.assertNotIn("right", (settings.userPassword.value, settings.userToken.value))

	def test_plex_tv(self):
		library = mock.Mock(lastError=None)
		library.getNewMyPlexToken.side_effect = lambda: library.g_myplex_password == "right" and "tok"
		self.open(web.PlexTvWebSignIn(library, "plex.tv"))
		with mock.patch.object(web.PlexTvPin, "ask", return_value={"username": "Ann", "id": 7}):
			self.assertIn("does not take", self.send(name="a@b", password="wrong"))
			self.assertIn("Signed in as Ann.", self.send(name="a@b", password="right"))
		self.assertEqual(self.page.getAccount(), {"token": "tok", "username": "Ann", "id": 7})


class TestTheChoice(unittest.TestCase):

	def ways(self, kind, password=""):
		screen = server.DPS_ServerConfig.__new__(server.DPS_ServerConfig)
		screen.current = mock.Mock()
		for name, value in (("serverKind", kind), ("myplexUsername", "a@b"), ("myplexPassword", password)):
			getattr(screen.current, name).value = value
		return [x[0] for x in screen.getWaysToSignIn()]

	def test_the_best_one_is_first(self):
		page = "Enter name and password on the phone or PC"
		self.assertEqual(self.ways("jellyfin"), ["Quick Connect (recommended)", page])
		self.assertEqual(self.ways("emby"), [page, "Emby Connect"])
		self.assertEqual(self.ways("plex"), ["With a code at plex.tv/link (recommended)", page])
		self.assertEqual(len(self.ways("plex", "secret")), 3)


if __name__ == "__main__":
	unittest.main()
