# -*- coding: utf-8 -*-
"""What enigma2 pays for an installed plugin that nobody opens, and what is set
up when somebody does: folders, skin, views."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from Components.config import config  # noqa: E402

from DreamPlex import DP_Environment  # noqa: E402

SKINS = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "skins")

START = """
import sys
sys.path[:0] = %r
from DreamPlex import plugin
plugin.autostart(0)
plugin.sessionStart(0, session=object())
print(",".join(sorted(x for x in sys.modules if x.startswith("DreamPlex"))))
"""


class TestTheStart(unittest.TestCase):
	def testOnlyTheSettingsAreLoaded(self):
		paths = [helpers.STUBS_DIR, os.path.join(helpers.REPO_ROOT, "src")]
		out = subprocess.run([sys.executable, "-B", "-c", START % paths], capture_output=True, text=True)
		self.assertEqual(out.returncode, 0, out.stderr)
		self.assertEqual(out.stdout.strip().splitlines()[-1], "DreamPlex,DreamPlex.DP_Config,DreamPlex.plugin")


class TestWhereItIsFound(unittest.TestCase):
	def testAtLeastInThePluginBrowser(self):
		from DreamPlex import plugin
		settings = config.plugins.dreamplex
		places = (settings.showInPlugins, settings.showInExtensions, settings.showInMainMenu)
		for place in places:
			self.addCleanup(setattr, place, "value", place.value)
		where = ("WHERE_PLUGINMENU", "WHERE_EXTENSIONSMENU", "WHERE_MENU")
		for values, expected in (((True, True, True), where), ((True, False, False), where[:1]), ((False, True, False), where[1:2]), ((False, False, True), where[2:]), ((False, False, False), where[:1])):
			for place, value in zip(places, values):
				place.value = value
			with mock.patch.object(plugin, "PluginDescriptor") as descriptor:
				for name in where:
					setattr(descriptor, name, name)
				plugin.Plugins()
			found = [x.kwargs["where"][0] for x in descriptor.call_args_list if isinstance(x.kwargs["where"], list)]
			self.assertEqual(tuple(found), expected)


class TestTheServers(unittest.TestCase):
	def testEveryStoredServerExists(self):
		from DreamPlex.DP_Config import initPlexServerConfig
		plexConfig = config.plugins.dreamplex
		before = plexConfig.entriescount.value, list(plexConfig.Entries)
		self.addCleanup(lambda: (setattr(plexConfig.entriescount, "value", before[0]), plexConfig.Entries.__setitem__(slice(None), before[1])))
		plexConfig.entriescount.value = len(plexConfig.Entries) + 2
		initPlexServerConfig()
		self.assertEqual(len(plexConfig.Entries), plexConfig.entriescount.value)
		initPlexServerConfig()  # opening the plugin does not add them again
		self.assertEqual(len(plexConfig.Entries), plexConfig.entriescount.value)


class TestTheSkin(unittest.TestCase):
	def setUp(self):
		self.root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.root)
		self.resolution = "FHD"
		self.used, self.loadedFiles, self.isLoaded = [], [], True
		self.environment = DP_Environment.Environment()
		self.environment.useSkin = lambda files: self.used.append(os.path.basename(os.path.dirname(files[0])))
		for name, value in (
			("resolveFilename", lambda scope, base="": os.path.join(self.root, scope, base)),
			("getBoxResolution", lambda: self.resolution),
			("getSkinResolution", lambda: "FHD" if "FHD" in self.used[-1] or "HighRes" in self.used[-1] else "HD"),
			("loadSkinParams", lambda: None),
			("skinLoader", mock.Mock(load=lambda path, *x: (self.loadedFiles.append(path), self.used.append("loaded")), isLoaded=lambda: self.isLoaded)),
			("registerPlexFonts", lambda: None),
		):
			patch = mock.patch.object(DP_Environment, name, value)
			patch.start()
			self.addCleanup(patch.stop)
		self.skins = os.path.join(self.root, "SCOPE_PLUGINS", "Extensions", "DreamPlex", "skins")
		config.plugins.dreamplex.skinfolderpath.value = self.skins
		for name in ("default", "default_FHD", "BlueMod", "BlueMod_FHD", "Plex_Experience", "HighRes"):
			self.addSkin(self.skins, name)
		os.makedirs(os.path.join(self.root, "SCOPE_SKIN", "Metrix"))

	def addSkin(self, folder, name, body="", params="<xml/>"):
		os.makedirs(os.path.join(folder, name), exist_ok=True)
		with open(os.path.join(folder, name, "skin.xml"), "w") as handle:
			handle.write(f"<skin>{body}</skin>")
		with open(os.path.join(folder, name, "params"), "w") as handle:
			handle.write(params)

	def choose(self, name):
		self.environment.initSkinChoices()
		self.environment.prepared = True
		config.plugins.dreamplex.skin.value = name
		self.environment.skinProblem = None
		self.environment.loadSkin()
		return self.used[-2] if self.used else None

	def testTheChoices(self):
		open(os.path.join(self.root, "SCOPE_SKIN", "Metrix", "skin_dreamplex.xml"), "w").close()
		self.environment.initSkinChoices()
		self.assertEqual(config.plugins.dreamplex.skin.choices, [("default", "Default"), "BlueMod", "HighRes", "Plex_Experience", "~Metrix"])

	def testTheResolutionOfTheBox(self):
		self.assertEqual(self.choose("BlueMod"), "BlueMod_FHD")
		self.environment.loadedSkin = None
		self.resolution = "WQHD"
		self.assertEqual(self.choose("BlueMod"), "BlueMod_FHD")
		self.resolution = "HD"
		self.assertEqual(self.choose("BlueMod"), "BlueMod_FHD")
		self.addSkin(self.skins, "BlueMod_HD")
		self.environment.loadedSkin = None
		self.assertEqual(self.choose("BlueMod"), "BlueMod_HD")
		self.assertIsNone(self.environment.skinProblem)

	def testAnotherSkinWithoutARestart(self):
		self.choose("default")
		count = len(self.used)
		self.choose("default")
		self.assertEqual(len(self.used), count, "the same skin is loaded once")
		self.assertEqual(self.choose("Plex_Experience"), "Plex_Experience")

	def testAnotherSkinFreesThePictures(self):
		"""Seen on a box after eleven skins: GL_OUT_OF_MEMORY, no background."""
		with mock.patch.object(DP_Environment, "clearPixmapCache") as clear:
			self.isLoaded = False
			self.choose("default")
			clear.assert_not_called()  # nothing of this plugin is there yet
			self.isLoaded = True
			self.choose("default")
			clear.assert_not_called()
			self.choose("Plex_Experience")
			clear.assert_called_once_with()
		with mock.patch.object(DP_Environment, "clearPixmapCache", None):  # OpenViX
			self.assertEqual(self.choose("BlueMod"), "BlueMod_FHD")

	def testTheBoxChangedItsSkin(self):
		"""openATV does that without a restart and forgets the screens of the plugins"""
		self.choose("default")
		count = len(self.used)
		self.isLoaded = False
		self.choose("default")
		self.assertGreater(len(self.used), count)

	def testASkinInTheOneOfTheBox(self):
		open(os.path.join(self.root, "SCOPE_SKIN", "Metrix", "skin.xml"), "w").close()
		with open(os.path.join(self.root, "SCOPE_SKIN", "Metrix", "skin_dreamplex.xml"), "w") as handle:
			handle.write("<skin/>")
		self.choose("~Metrix")
		self.assertEqual(os.path.basename(self.loadedFiles[-1]), "skin_dreamplex.xml")

	def testABrokenSkinIsReplaced(self):
		for body, params in (("<screen>", "<xml/>"), ("", "<xml>"), ('<screen><ePixmap pixmap="/gone/a.png"/></screen>', "<xml/>"), ('<screen><widget pixmaps="/gone/a.png,/gone/b.png"/></screen>', "<xml/>")):
			self.addSkin(self.skins, "Broken", body, params)
			self.assertEqual(self.choose("Broken"), "default_FHD", body)
			self.assertIn("Broken", self.environment.skinProblem)

	def testTheBoxChangedItsResolution(self):
		"""openATV does that without a restart: the same skin again, in the new size"""
		self.choose("default")
		count = len(self.loadedFiles)
		self.resolution = "WQHD"
		self.choose("default")
		self.assertEqual(len(self.loadedFiles), count + 1)

	def testTheSkinsOfThePlugin(self):
		"""no picture is missing in the skins of the package"""
		for name in sorted(os.listdir(SKINS)):
			for fileName in ("skin.xml", "params"):
				with open(os.path.join(SKINS, name, fileName), encoding="utf-8") as handle:
					text = handle.read()
				for path in set(re.findall(r'/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/([^",:]+\.(?:png|jpg|svg|ttf))', text)):
					self.assertTrue(os.path.exists(os.path.join(SKINS, "..", path)), f"{name}/{fileName}: {path}")


class TestWithoutAHardDisk(unittest.TestCase):
	def folders(self, mounts, usable):
		plexConfig = config.plugins.dreamplex
		items = (plexConfig.playerTempPath, plexConfig.mediafolderpath, plexConfig.cachefolderpath, plexConfig.configfolderpath)
		before = [x.value for x in items]
		self.addCleanup(lambda: [setattr(x, "value", y) for x, y in zip(items, before)])
		for item, value in zip(items, ("/hdd/dreamplex/", "/hdd/dreamplex/media/", "/hdd/dreamplex/cache/", "/hdd/dreamplex/config/")):
			item.value = value
		with mock.patch.object(DP_Environment, "ismount", lambda x: x.replace("\\", "/").rsplit(":", 1)[-1] in mounts), \
				mock.patch.object(DP_Environment, "isdir", lambda x: usable), \
				mock.patch.object(DP_Environment, "access", lambda *x: usable), \
				mock.patch.object(DP_Environment, "checkDirectory", lambda x: None):
			DP_Environment.Environment().initFolders()
		return [x.value for x in items]

	def testAUsableDiskIsKept(self):
		self.assertEqual(self.folders((), True)[1], "/hdd/dreamplex/media/")

	def testAStick(self):
		self.assertEqual(self.folders(("/media/usb",), False)[3], "/media/usb/dreamplex/config/")

	def testNothingAtAll(self):
		self.assertEqual(self.folders((), False), ["/tmp/dreamplex/", "/tmp/dreamplex/media/", "/tmp/dreamplex/cache/", "/etc/enigma2/dreamplex/"])


if __name__ == "__main__":
	unittest.main()
