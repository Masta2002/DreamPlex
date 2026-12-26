# -*- coding: utf-8 -*-
"""The log holds no token, plex.tv is checked, half a picture is never kept."""

import os
import ssl
import sys
import tempfile
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex.__common__ import downloadToFile, getSslContext, maskSecrets  # noqa: E402


class TestMaskSecrets(unittest.TestCase):
	def testEveryFormOfAToken(self):
		for text in (
			"http://1.2.3.4:32400/a?X-Plex-Token=SECRET&b=1",
			"{'X-Plex-Token': 'SECRET'}",
			"{b'X-Plex-Token': b'SECRET'}",
			'<user authenticationToken="SECRET" id="1">',
			'accessToken="SECRET"',
			"token: SECRET",
			"plex.tvPassword: SECRET",
			"Authorization: Basic U0VDUkVU",
		):
			masked = maskSecrets(text)
			self.assertNotIn("SECRET", masked)
			self.assertNotIn("U0VDUkVU", masked)
			self.assertIn("********", masked)

	def testTheRestStaysReadable(self):
		self.assertEqual(maskSecrets("http://a/b?X-Plex-Token=SECRET&width=5"), "http://a/b?X-Plex-Token=********&width=5")
		self.assertEqual(maskSecrets("token: None"), "token: None")
		self.assertEqual(maskSecrets("title: The Token"), "title: The Token")


class TestSslContext(unittest.TestCase):
	def testPlexTvIsChecked(self):
		for host in ("plex.tv", "plex.tv:443", "clients.plex.tv", "1-2-3-4.abc.plex.direct:32400"):
			self.assertEqual(getSslContext(host).verify_mode, ssl.CERT_REQUIRED, host)

	def testAServerInTheNetworkIsNot(self):
		for host in ("192.168.1.5:32400", "nas", "evil-plex.tv.example.com"):
			self.assertEqual(getSslContext(host).verify_mode, ssl.CERT_NONE, host)


class PictureHandler(BaseHTTPRequestHandler):
	def do_GET(self):
		if self.path == "/ok" and self.headers.get("X-Plex-Token") == "abc":
			self.send_response(200)
			self.end_headers()
			self.wfile.write(b"picture")
		elif self.path == "/empty":
			self.send_response(200)
			self.end_headers()
		else:
			self.send_response(404)
			self.end_headers()

	def log_message(self, *args):
		pass


class TestDownloadToFile(unittest.TestCase):
	def setUp(self):
		self.server = HTTPServer(("127.0.0.1", 0), PictureHandler)
		Thread(target=self.server.serve_forever, daemon=True).start()
		self.base = f"http://127.0.0.1:{self.server.server_port}"
		self.folder = tempfile.TemporaryDirectory()
		self.target = os.path.join(self.folder.name, "poster.jpg")
		self.answers = []

	def tearDown(self):
		self.server.shutdown()
		self.server.server_close()
		self.folder.cleanup()

	def load(self, path):
		count = len(self.answers) + 1
		downloadToFile(self.base + path, self.target, {"X-Plex-Token": "abc"}, lambda target, error: self.answers.append((target, error)))
		end = time.time() + 10  # the answer comes from a worker thread
		while len(self.answers) < count and time.time() < end:
			time.sleep(0.01)

	def testAPictureArrives(self):
		self.load("/ok")
		self.assertEqual(self.answers, [(self.target, None)])
		self.assertEqual(os.listdir(self.folder.name), ["poster.jpg"])

	def testAFailureLeavesNothing(self):
		for path in ("/empty", "/missing"):
			self.load(path)
			self.assertIsNotNone(self.answers[-1][1])
			self.assertEqual(os.listdir(self.folder.name), [])


if __name__ == "__main__":
	unittest.main()
