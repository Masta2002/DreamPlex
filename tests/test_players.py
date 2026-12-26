# -*- coding: utf-8 -*-
"""Which player a title gets and what the players of ServiceApp are told."""
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import DreamPlex.DP_Players as module  # noqa: E402
from test_transcode import PlaybackTestCase  # noqa: E402

players = module.players
PLEX = module.config.plugins.dreamplex
CODES = {"de": ("German", ""), "ger": ("German", ""), "deu": ("German", ""), "en": ("English", ""), "eng": ("English", "")}


class _Setup:

	def use(self, setting="4097", installed=True, xcode=1, dts="no", truehd="no", autoLanguage=False):
		for item, value in ((PLEX.playerService, setting), (PLEX.autoLanguage, autoLanguage)):
			self.addCleanup(setattr, item, "value", item.value)
			item.value = value
		plugin = types.ModuleType("Plugins.SystemPlugins.ServiceApp.plugin")
		plugin.exteplayer3_xcode = lambda: xcode
		names = "Plugins.SystemPlugins", "Plugins.SystemPlugins.ServiceApp"
		settings = types.SimpleNamespace(dts_transcoding=mock.Mock(value=dts), truehd_transcoding=mock.Mock(value=truehd))
		for patch in (
			mock.patch.object(module, "isServiceAppInstalled", lambda: installed),
			mock.patch.object(module, "exists", lambda path: True),
			mock.patch.object(module, "LanguageCodes", CODES),
			mock.patch.object(module.language, "getLanguage", lambda: "de_DE", create=True),
			mock.patch.object(module.config.plugins, "serviceapp", types.SimpleNamespace(exteplayer3={"serviceexteplayer3": settings}), create=True),
			mock.patch.dict(sys.modules, {**{x: types.ModuleType(x) for x in names}, plugin.__name__: plugin})
		):
			patch.start()
			self.addCleanup(patch.stop)


class TestTheChoice(_Setup, unittest.TestCase):

	def test_the_setting(self):
		for setting, codec, wanted, installed, expected in (
			("4097", "dca", None, True, 4097),
			("5002", "ac3", None, True, 5002),
			("5002", "ac3", None, False, 4097),
			("5002dts", "dca", None, True, 5002),
			("5002dts", "TrueHD", None, True, 5002),
			("5002dts", "eac3", None, True, 4097),
			("5002dts", "dca", None, False, 4097),
			("4097", "aac", 5001, True, 5001),
			("5002", "dca", 4097, True, 4097)
		):
			with self.subTest(setting=setting, codec=codec, wanted=wanted, installed=installed):
				self.use(setting, installed)
				self.assertEqual(players.getServiceId(codec, wanted), expected)
				self.doCleanups()

	def test_the_installed_ones(self):
		self.use()
		self.assertEqual([x[1] for x in players.getInstalled()], [4097, 5001, 5002])
		self.doCleanups()
		self.use(installed=False)
		self.assertEqual([x[1] for x in players.getInstalled()], [4097])

	def test_the_program_of_a_player(self):
		self.use("5001")
		with mock.patch.object(module, "exists", lambda path: path == "/usr/bin/gstplayer"):
			self.assertEqual(players.getProgram(5001), "gstplayer")  # the old one
			self.assertEqual(players.getServiceId(), 5001)
			self.assertEqual(players.getServiceId(wanted=5002), 4097)
			self.assertEqual(players.getInstalled()[1:], [("ServiceApp gstplayer", 5001)])
		self.assertEqual(players.getProgram(5001), "gstplayer2")

	def test_the_system_check(self):
		self.use()
		self.assertEqual([x[:2] for x in players.getChecks("4097")], [("ServiceApp", True), ("gstplayer2", True), ("exteplayer3", True)])
		with mock.patch.object(module, "exists", lambda path: "gstplayer" in path):
			self.assertEqual([x[:2] for x in players.getChecks("4097")], [("ServiceApp", True), ("gstplayer2", True)])
			self.assertEqual(players.getChecks("5002dts")[-1], ("exteplayer3", False, "exteplayer3"))
		self.doCleanups()
		self.use(installed=False)
		with mock.patch.object(module, "exists", lambda path: False):
			self.assertEqual(players.getChecks("4097"), [])
			self.assertEqual([x[:2] for x in players.getChecks("5001")], [("ServiceApp", False), ("gstplayer2", False)])

	def test_options(self):
		self.use()
		self.assertEqual(players.getOptions(4097, 1, True), "")
		self.assertEqual(players.getOptions(5001, 1, True), "#sapp_audio_id=1")
		self.assertEqual(players.getOptions(5002, None, False), "")
		self.assertEqual(players.getOptions(5002, 0, True), "#sapp_audio_id=0&sapp_dts_ac3=1&sapp_truehd_ac3=1")
		self.doCleanups()
		self.use(dts="eac3")
		self.assertEqual(players.getOptions(5002, None, True), "#sapp_truehd_ac3=1")
		self.doCleanups()
		self.use(xcode=0)
		self.assertEqual(players.getOptions(5002, None, True), "")

	def test_the_sound_track(self):
		tracks = [{"languageCode": "eng"}, {"languageCode": "ger", "codec": "dca"}, {"languageCode": "ger", "selected": "1"}]
		for autoLanguage, given, expected in ((False, tracks, 2), (True, tracks, 2), (True, tracks[:2], 1), (False, tracks[:2], None), (True, tracks[1:2], None), (True, [], None)):
			self.use(autoLanguage=autoLanguage)
			self.assertEqual(players.getAudioPosition(given), expected)
			self.doCleanups()


class TestTheAnswerOfTheServer(_Setup, PlaybackTestCase):

	STREAMS = '<Stream id="1" index="0" streamType="1" codec="hevc"/><Stream id="2" streamType="2" codec="ac3" languageCode="eng"/><Stream id="3" streamType="2" codec="dca" languageCode="ger" selected="1"/><Stream id="4" streamType="3" key="/library/streams/4" codec="srt"/><Stream id="5" streamType="3" codec="srt"/><Stream id="6" streamType="3" codec="pgs" selected="1"/>'

	def play(self, **more):
		self.mock.add_xml("/library/metadata/1001", f'<MediaContainer size="1"><Video ratingKey="1001" key="/library/metadata/1001" type="movie" title="A film"><Media id="1" audioCodec="dca"><Part id="2" key="/library/parts/2/file.mkv" file="/film.mkv">{self.STREAMS}</Part></Media></Video></MediaContainer>')
		self.mock.add_raw("/video/:/transcode/universal/start.m3u8", "application/vnd.apple.mpegurl", helpers.fixture("start.m3u8"))
		return self.playFirstPart(self.newPlex(playbackType="0", **more))

	def test_the_receiver_converts_instead_of_the_server(self):
		self.use("5002")
		data = self.play(convertSound=True)
		self.assertEqual((data["serviceId"], data["playbackType"], data["options"]), (5002, "0", "#sapp_audio_id=1&sapp_dts_ac3=1&sapp_truehd_ac3=1"))
		self.assertIn("/library/parts/2/file.mkv", data["playUrl"])
		self.assertNotIn("sapp_", data["playUrl"])
		self.assertEqual(data["subtitlePosition"], 1)

	def test_the_server_converts_for_the_others(self):
		for setting, xcode in (("4097", 1), ("5001", 1), ("5002", 0)):
			self.use(setting, xcode=xcode)
			data = self.play(convertSound=True)
			self.assertEqual((data["playbackType"], data["options"]), ("1", ""))
			self.doCleanups()
			self.setUp()


if __name__ == "__main__":
	unittest.main()
