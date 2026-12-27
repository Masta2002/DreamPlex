# -*- coding: utf-8 -*-
"""A new server gets its address from the search, and nobody signs in at an address without a server."""
import unittest
from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_Server as server
from DreamPlex.DP_Config import initServerEntryConfig

EMBY = {"kind": "emby", "serverName": "PC", "server": "10.0.0.5", "port": 8097, "isSecure": False}


class _Case(unittest.TestCase):

	def setUp(self):
		self.entries = server.config.plugins.dreamplex.Entries
		self.current = self.add("emby")
		self.current.name.value, self.current.port.value = "Emby", 8096
		self.texts = {"help": mock.Mock()}
		self.screen = server.DPS_ServerConfig.__new__(server.DPS_ServerConfig)
		self.screen.current, self.screen.session, self.screen.authenticated, self.screen.execing = self.current, mock.Mock(), True, True
		self.screen.createSetup, self.screen.updateHelp = mock.Mock(), mock.Mock()
		for patch in (
			mock.patch.object(server.DPS_ServerConfig, "__getitem__", lambda screen, name: self.texts[name], create=True),
			mock.patch.object(server, "runInThread", lambda work, onDone, screen=None: onDone(work(), None))
		):
			patch.start()
			self.addCleanup(patch.stop)

	def add(self, kind):
		entry = initServerEntryConfig()
		self.addCleanup(self.entries.remove, entry)
		entry.serverKind.value = kind
		return entry

	def search(self, *found):
		with mock.patch.object(server.mediaBrowserFinder, "search", return_value=list(found)) as search:
			self.screen.searchServer()
		search.assert_called_once_with(("emby", ))


class TestTheSearch(_Case):

	def test_the_only_one_is_taken(self):
		self.search(EMBY)
		self.assertEqual((self.current.ip.value, self.current.port.value, self.current.name.value), ([10, 0, 0, 5], 8097, "Emby"))
		self.assertIn("PC (10.0.0.5:8097)", self.texts["help"].setText.call_args[0][0])
		self.screen.createSetup.assert_called_once_with()

	def test_not_the_one_that_is_there_already(self):
		other = self.add("emby")
		other.ip.value, other.port.value = [10, 0, 0, 5], 8097
		self.search(EMBY)
		self.assertEqual(self.current.port.value, 8096)

	def test_several_are_asked_for(self):
		self.search(EMBY, dict(EMBY, server="10.0.0.6"))
		callback, screen = self.screen.session.openWithCallback.call_args[0]
		self.assertIs(screen, server.ChoiceBox)
		callback(None)
		self.assertEqual(self.current.ip.value, self.current.ip.default)
		callback(self.screen.session.openWithCallback.call_args[1]["list"][1])
		self.assertEqual(self.current.ip.value, [10, 0, 0, 6])

	def test_what_was_entered_stays(self):
		self.current.ip.value = [10, 0, 0, 9]
		self.search(EMBY)
		self.assertEqual(self.current.ip.value, [10, 0, 0, 9])

	def test_a_plex_server_brings_its_name(self):
		self.current.serverKind.value = "plex"
		with mock.patch.object(server, "PlexGdm") as client:
			client.return_value.getServerList.return_value = [{"serverName": "Den", "server": "10.0.0.7", "port": "32400"}]
			self.screen.searchServer()
		self.assertEqual((self.current.ip.value, self.current.port.value, self.current.name.value), ([10, 0, 0, 7], 32400, "Den"))


class TestTheSignIn(_Case):

	def press(self, isOnline):
		with mock.patch.object(server, "testPlexConnectivity", return_value=isOnline) as asked:
			self.current.ip.value, self.current.port.value = [10, 0, 0, 5], 8097
			self.screen.keyBlue()
		asked.assert_called_once_with("10.0.0.5", 8097)

	def test_only_where_a_server_answers(self):
		self.press(False)
		self.assertIn("10.0.0.5:8097", self.screen.session.open.call_args[0][1])
		self.screen.session.openWithCallback.assert_not_called()
		self.press(True)
		self.assertIs(self.screen.session.openWithCallback.call_args[0][1], server.ChoiceBox)


if __name__ == "__main__":
	unittest.main()
