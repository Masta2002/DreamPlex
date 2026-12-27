# -*- coding: utf-8 -*-
"""The free TV channels of Plex: what is listed, the guide, and only with an account."""
import unittest
from datetime import datetime
from json import dumps
from unittest import mock
from xml.etree.ElementTree import fromstring

try:
	from tests import helpers, plexmock
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock

helpers.setup_environment()

import DreamPlex.DP_PlexChannels as channels

NOW = datetime(2026, 12, 27, 20, 0).timestamp()
ROOT = {"MediaProvider": {"Feature": [{"type": "other"}, {
	"PromotedGridChannelFilter": [{"title": "Featured", "key": "/lineups/plex/channels/featured"}],
	"GridChannelFilter": [{"title": "News", "key": "/lineups/plex/channels?genre=news"}, {"title": "Films", "key": "/lineups/plex/channels?genre=films"}, {"title": "Broken"}]
}]}}


def channel(name, **media):
	return {"title": name, "gridKey": f"key {name}", "Media": [{"Part": [{"key": f"/library/parts/{name}.m3u8"}], **media}]}


def show(title, begin, end, **more):
	return {"title": title, "Media": [{"beginsAt": int(NOW + begin * 60), "endsAt": int(NOW + end * 60)}], **more}


class _Case(unittest.TestCase):

	def setUp(self):
		self.server = plexmock.MockPMS().start()
		self.addCleanup(self.server.stop)
		self.plex = helpers.make_plex_instance(host=self.server.host, port=self.server.port)
		self.plex.serverConfig_myplexToken = "account"
		patch = mock.patch.object(channels.PlexChannels, "ADDRESS", f"http://{self.server.address}/epg")
		patch.start()
		self.addCleanup(patch.stop)
		self.channels = channels.PlexChannels(self.plex)

	def answer(self, path, data):
		self.server.add_raw(f"/epg{path}", "application/json", dumps(data))

	def asked(self, path):
		return self.server.requests_for(f"/epg{path}")


class TestTheChannels(_Case):

	def test_the_groups(self):
		self.answer("/", ROOT)
		self.assertEqual([x[0] for x in self.channels.getGroups()], ["Featured", "All channels", "Films", "News"])
		self.assertEqual(self.asked("/")[0]["headers"].get("x-plex-token"), "account")

	def test_all_of_them_without_groups(self):
		self.server.add_error("/epg/", 500)
		self.assertEqual(self.channels.getGroups(), [("All channels", self.channels.ALL)])

	def test_no_encrypted_one(self):
		self.answer(self.channels.ALL, {"MediaContainer": {"Channel": [channel("b"), channel("X", drm=True), channel("A"), {"title": "nothing"}, {"title": "Y", "Media": [{"Part": [{"key": "/y", "drm": "widevine"}]}]}]}})
		rows = self.channels.getChannels(self.channels.ALL)
		self.assertEqual([x["name"] for x in rows], ["A", "b"])
		self.assertTrue(self.channels.getUrl(rows[0]).endswith("/epg/library/parts/A.m3u8?X-Plex-Token=account"))

	def test_an_answer_that_is_no_list(self):
		for body in ("<html>", "[]"):
			self.server.add_raw("/epg/x", "text/html", body)
			self.assertEqual(self.channels.getChannels("/x"), [])

	def test_the_guide(self):
		def day(*shows):
			return {"MediaContainer": {"Metadata": list(shows)}}

		row = {"guide": "a b"}
		self.answer("/grid", day(show("Old", -60, -10), show("Next", 30, 60), show("Pilot", -10, 30, grandparentTitle="Bones", summary="Text")))
		self.assertEqual([x[2:] for x in self.channels.getGuide(row, NOW)], [("Bones: Pilot", "Text"), ("Next", "")])
		self.assertEqual([x["query"] for x in self.asked("/grid")], [{"channelGridKey": ["a b"], "date": ["2026-12-27"]}])
		self.answer("/grid", day())
		self.server.reset_requests()
		self.assertEqual(self.channels.getGuide(row, NOW), [])
		self.assertEqual([x["query"]["date"][0] for x in self.asked("/grid")], ["2026-12-27", "2026-12-26", "2026-12-28"])
		self.server.reset_requests()
		self.assertEqual(self.channels.getGuide({"guide": ""}, NOW), [])
		self.assertEqual(self.asked("/grid"), [])


class TestTheMenu(_Case):

	def names(self):
		return [x[0] for x in self.plex.getMenuOfServer("x")]

	def test_only_with_an_account(self):
		self.assertIn("Plex channels", self.names())
		self.plex.serverConfig_myplexToken = ""
		self.assertNotIn("Plex channels", self.names())

	def test_an_account_without_a_server(self):
		with mock.patch.object(self.plex, "getAllSectionsXmlTree", return_value=fromstring("<MediaContainer/>")):
			self.assertEqual(self.plex.getAllSections(), [])  # a server without libraries
			self.plex.serverConfig_connectionType = "2"
			self.assertEqual([x[0] for x in self.plex.getAllSections()], ["Plex channels"])
			self.assertEqual(self.plex.getAllSections(myFilter="movies"), [])


class List:
	def __init__(self, rows):
		self.rows, self.index, self.onSelectionChanged = rows, 0, []

	def setList(self, rows):
		self.rows, self.index = rows, 0

	def getSelectedIndex(self):
		return self.index

	def moveToIndex(self, index):
		self.index = index
		for x in self.onSelectionChanged:
			x()


class Text:
	def __init__(self, text=""):
		self.text = text

	def setText(self, text):
		self.text = text


class Page(channels.DPS_PlexChannels):
	"""The screen without the parts of enigma2."""

	def __init__(self, plex):
		self.parts = {"menu": List([]), "status": Text(), "name": Text(), "guide": Text()}
		self["menu"].onSelectionChanged.append(self.onMoved)
		self.title, self.isClosed = "", False
		self.plexInstance, self.channels = plex, channels.PlexChannels(plex)
		self.rows, self.groups, self.groupIndex, self.guides, self.wanted = [], [], None, {}, None
		self.guideTimer = mock.Mock()

	def __getitem__(self, name):
		return self.parts[name]

	def setTitle(self, title):
		self.title = title

	def close(self):
		self.isClosed = True


class TestTheScreen(_Case):

	def setUp(self):
		_Case.setUp(self)
		self.waiting = []
		for patch in (mock.patch.object(channels, "runInThread", lambda work, onDone, screen=None: self.waiting.append((work, onDone))), mock.patch.object(channels, "time", lambda: NOW)):
			patch.start()
			self.addCleanup(patch.stop)
		self.answer("/", ROOT)
		self.answer("/lineups/plex/channels", {"MediaContainer": {"Channel": [channel("A"), channel("B")]}})
		self.answer("/grid", {"MediaContainer": {"Metadata": [show("Film", -10, 30, summary="Text"), show("Next", 30, 60)]}})
		self.page = Page(self.plex)
		self.page.openGroups()

	def work(self):
		work, onDone = self.waiting.pop(0)
		onDone(work(), None)

	def test_groups_channels_guide_and_back(self):
		page = self.page
		self.assertEqual(page["status"].text, "Loading...")
		self.work()
		page["menu"].moveToIndex(1)
		page.keyOk()
		self.assertEqual((page.title, page["menu"].rows), ("All channels", []))
		self.work()
		self.assertEqual((page["menu"].rows, page["name"].text), (["A", "B"], "A"))
		page.readGuide()
		self.work()
		self.assertEqual([x for x in page["guide"].text.split("\n") if x], ["19:50  Film", "Text", "20:30  Next"])
		page.guideTimer.start.reset_mock()
		page.onMoved()  # it is known already
		page.guideTimer.start.assert_not_called()
		page.keyCancel()
		self.assertEqual((page.title, page["menu"].index, page["name"].text), ("Plex channels", 1, ""))
		page.keyCancel()
		self.assertTrue(page.isClosed)

	def test_back_before_the_answer(self):
		self.work()
		self.page.keyOk()
		self.page.keyCancel()
		self.work()
		self.assertEqual(self.page["menu"].rows, ["Featured", "All channels", "Films", "News"])

	def test_no_channels_say_why(self):
		self.work()
		self.server.add_error("/epg/lineups/plex/channels", 429)
		self.page["menu"].moveToIndex(1)
		self.page.keyOk()
		self.work()
		self.assertTrue(self.page["status"].text)
		self.assertNotEqual(self.page["status"].text, "Loading...")
		self.page.keyOk()  # nothing to open

	def test_the_player_leaves_on_its_channel(self):
		self.work()
		self.page.keyOk()
		self.page.rows = [{"name": x, "guide": "", "summary": "", "stream": ""} for x in "ABC"]
		self.page.onPlayerClosed(2)
		self.assertEqual(self.page["menu"].index, 2)


if __name__ == "__main__":
	unittest.main()
