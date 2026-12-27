# -*- coding: utf-8 -*-
"""Similar titles after a film, the panel about a title, the copy of a server, new pictures, texts of the help."""
import ast
import os
import tempfile
import unittest

from unittest import mock

try:
	from tests import helpers, test_wall
except ImportError:  # direct invocation from the tests directory
	import helpers
	import test_wall

helpers.setup_environment()

from Components.config import config  # noqa: E402
from DreamPlex import DP_Config, DP_Server, DP_Wall as wall  # noqa: E402
from DreamPlex.DP_CleanUp import StoredFiles  # noqa: E402

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex")


class TestSimilarTitles(test_wall._Case):

	def offer(self, answer, execing=True, found=True):
		film = test_wall.video("7", "Like it")
		self.server.add_xml("/library/metadata/1/similar", test_wall.container(*[film] if found else []))
		screen = mock.Mock(execing=execing)
		with mock.patch.object(wall, "runInThread", lambda work, onDone, screen: onDone(work(), None)):
			wall.similarTitles.offer(screen, answer)
		return screen.session.open.call_args

	def film(self, **more):
		return dict({"type": "movie", "ratingKey": "1", "server": f"{self.server.host}:{self.server.port}"}, **more)

	def test_after_a_film(self):
		args = self.offer((False, self.film()))[0]
		self.assertIs(args[0], wall.DPS_StageWall)
		self.assertEqual([x[1]["title"] for x in args[2]()[0]], ["Like it"])
		self.assertFalse(args[4], "no library, its last title is not remembered")

	def test_not_always(self):
		film = self.film()
		for answer in ((False, ), None, (True, ("data", )), (False, self.film(type="episode")), (False, {})):
			self.assertIsNone(self.offer(answer), answer)
		self.assertIsNone(self.offer((False, film), execing=False), "something else is open")
		self.assertIsNone(self.offer((False, film), found=False))
		with mock.patch.object(config.plugins.dreamplex.similarAtEnd, "value", False):
			self.assertIsNone(self.offer((False, film)))


class TestThePanel(test_wall._Case):

	def test_it_shows_the_title(self):
		with mock.patch.object(wall, "ScrollLabel", mock.Mock()):
			screen = self.open(wall.DPS_TitleInfo, {"title": "A film", "summary": "About it", "ratingKey": "1", "thumb": "/t/1"})
		self.assertEqual(screen.pictures.wanted, [("poster", "1", "poster")])


class TestTheCopyOfAServer(unittest.TestCase):

	def test_the_values_but_not_the_user(self):
		entries = config.plugins.dreamplex.Entries
		source = DP_Config.initServerEntryConfig()
		self.addCleanup(lambda: entries.remove(source))
		source.name.value, source.port.value, source.ip.value = "Home", 1234, [1, 2, 3, 4]
		source.myplexCurrentHomeUser.value = "Child"
		new = DP_Config.copyServerEntryConfig(source)
		self.addCleanup(lambda: entries.remove(new))
		self.assertEqual((new.name.value, new.port.value, new.ip.value, new.myplexCurrentHomeUser.value), ("Home 2", 1234, [1, 2, 3, 4], ""))
		self.assertIsNot(new.ip.value, source.ip.value)
		self.assertNotEqual(new.id.value, source.id.value)
		with tempfile.TemporaryDirectory() as folder, mock.patch.object(config.plugins.dreamplex.configfolderpath, "value", folder):
			path = os.path.join(folder, "mountMappings")
			with open(path, "w") as handle:
				handle.write(f'<xml><server id="{source.id.value}"><mapping id="1"/></server></xml>')
			DP_Server.DPS_ServerConfig.copyMappings(mock.Mock(source=source, current=new))
			servers = DP_Server.getXmlContent(path).findall("server")
			self.assertEqual([(x.get("id"), len(x)) for x in servers], [(str(source.id.value), 1), (str(new.id.value), 1)])


class TestNewPictures(unittest.TestCase):

	def test_only_those_of_the_titles(self):
		names = ["home_1_poster_10x10_v2.jpg", "home_1_backdrop_10x10_v2.jpg", "home_1_backdrop_10x10_v2.m1v", "home_11_poster_10x10_v2.jpg", "home_2_poster_10x10_v2.jpg", "other_1_poster_10x10_v2.jpg", "home_1_poster_mine.jpg"]
		with tempfile.TemporaryDirectory() as folder:
			for name in names:
				open(os.path.join(folder, name), "w").close()
			self.assertEqual(StoredFiles(folder, folder).forgetTitles("home", ["1", "2"]), 0)
			self.assertEqual(sorted(os.listdir(folder)), sorted([names[2], names[3], names[5], names[6]]))


class TestTheHelp(unittest.TestCase):

	def test_no_key_has_an_empty_text(self):
		"""The help of enigma2 would show an empty line, None shows nothing."""
		found = 0
		for name in sorted(x for x in os.listdir(SRC) if x.endswith(".py")):
			with open(os.path.join(SRC, name), encoding="utf-8") as handle:
				tree = ast.parse(handle.read())
			for node in ast.walk(tree):
				if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "HelpableActionMap":
					found += 1
					self.assertNotIn("''", [ast.unparse(x) for x in ast.walk(node) if isinstance(x, ast.Constant)], f"{name}:{node.lineno}")
		self.assertGreater(found, 6)


if __name__ == "__main__":
	unittest.main()
