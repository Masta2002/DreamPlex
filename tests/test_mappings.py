# -*- coding: utf-8 -*-
"""The network drives: which file of the server is which one on the receiver."""
import os
import posixpath
import shutil
import tempfile
import types
import unittest

from functools import partial
from unicodedata import normalize
from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_Mappings as mappings
import DreamPlex.DP_PathSelector as selector
import DreamPlex.DP_Users as users
import DreamPlex.DP_View as view
import DreamPlex.DPH_Common as common


class _List(object):
	"""The real list, without the widget."""

	def __init__(self, serverID, tree, location):
		self.serverID, self.tree, self.location = serverID, tree, location
		self.l, self.scale = types.SimpleNamespace(setList=lambda rows: None), 1

	def moveToIndex(self, index):
		pass


class _Mappings(_List, mappings.DPS_MappingsEntryList):
	pass


class _Users(_List, users.DPS_UsersEntryList):
	pass


class _Folder(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp().replace("\\", "/")
		self.addCleanup(shutil.rmtree, self.folder)
		self.location = os.path.join(self.folder, "list")

	def write(self, text):
		with open(self.location, "w", encoding="utf-8") as handle:
			handle.write(text)


class TestTheFile(_Folder):

	def test_any_character_comes_back(self):
		for remote, local in ((u"C:\\Tom & Jerry\\", u"/media/net/Tom & Jerry/"), (u"/K\u00fcche/", u"/media/net/K\u00fcche/"), (u'/a "b" <c>/', u"/d/")):
			_Mappings("3", None, self.location).addNewMapping(remote, local)
			rows = _Mappings("3", common.getXmlContent(self.location), self.location)
			rows.buildList()
			self.assertEqual((rows.list[-1][0].get("remotePathPart"), rows.list[-1][0].get("localPathPart")), (remote, local))

	def test_a_file_of_an_old_version(self):
		self.write(u'<xml><server id="3"><mapping id="1" remotePathPart="/Tom & Jerry/" localPathPart="/K&#252;che &amp; Co/" /></server></xml>')
		mapping = common.getXmlContent(self.location).find("server/mapping")
		self.assertEqual((mapping.get("remotePathPart"), mapping.get("localPathPart")), (u"/Tom & Jerry/", u"/K\u00fcche & Co/"))

	def test_a_broken_file(self):
		self.write("<xml><server")
		self.assertIsNone(common.getXmlContent(self.location))

	def test_deleting_one_leaves_the_others(self):
		rows = _Mappings("3", None, self.location)
		for name in "abc":
			rows.addNewMapping("/" + name, "/x")
			rows.tree = common.getXmlContent(self.location)
			rows.buildList()
		rows.deleteSelectedMapping("2")
		self.assertEqual([x.get("remotePathPart") for x in common.getXmlContent(self.location).iter("mapping")], ["/a", "/c"])

	def test_the_number_of_a_new_one(self):
		# the highest of this server counts, a row written by hand may have none
		rows = "".join('<mapping%s remotePathPart="/a" localPathPart="/b" />' % x for x in (' id="10"', ' id="9"', ' id="x"', ""))
		self.write('<xml><server id="3">%s</server><server id="5"><mapping id="20" /></server></xml>' % rows)
		for number in ("11", "12"):
			_Mappings("3", None, self.location).addNewMapping("/new", "/x")
			self.assertEqual([x.get("id") for x in common.getXmlContent(self.location).findall("server")[0]][-1], number)

	def test_the_list_of_users_shows_neither_pin_nor_token(self):
		rows = _Users("3", None, self.location)
		rows.addNewUser("Tom & Jerry", "1234", "secret", "7")
		rows.reload()
		self.assertEqual([column[7] for column in rows.list[0][1:]], ["7", "Tom & Jerry", "****"])
		self.assertEqual(rows.list[0][0].get("token"), "secret")


class TestTheLocalFile(_Folder):

	def find(self, remoteFile, remotePart, kind="unixfile"):
		plex = helpers.make_plex_instance()
		plex.currentFile, plex.currentType, plex.locations = remoteFile, kind, ""
		return plex.checkFileLocation(remotePart, self.folder + "/")

	def file(self, name):
		path = self.folder + "/" + name
		with open(path, "w"):
			pass
		return "file:" + path

	def test_the_ways_to_write_the_folder(self):
		found = self.file("a.mkv")
		self.assertEqual(self.find("/volume1/a.mkv", "/volume1/"), found)
		self.assertEqual(self.find("/volume1/a.mkv", "/volume1"), found)
		for part in ("C:\\Videos\\", "C:/Videos/", "C:\\Videos"):
			self.assertEqual(self.find("C:\\Videos\\a.mkv", part, "winfile"), found)
		self.assertEqual(self.find("\\\\NAS\\Videos\\a.mkv", "\\\\NAS\\Videos\\", "UNC"), found)

	def test_names_with_a_percent_sign_or_an_umlaut(self):
		self.assertEqual(self.find("/v/100%25 a.mkv", "/v/"), False)
		self.assertEqual(self.find("/v/100%25 a.mkv", "/v/"), False)
		self.assertEqual(self.find("/v/50%20.mkv", "/v/") or self.file("50%20.mkv"), self.find("/v/50%20.mkv", "/v/"))
		name = u"K\u00fcche.mkv"
		self.file(name)
		self.assertTrue(self.find("/v/" + normalize("NFD", name), "/v/"))

	def test_a_mapping_of_another_folder(self):
		self.file("a.mkv")
		self.assertIs(self.find("/volume2/a.mkv", "/volume1/"), False)


class TestTheHelper(unittest.TestCase):

	def test_the_common_folders_go(self):
		def reduce(*paths):
			return view.DP_View.reduceMappings(None, *paths)

		self.assertEqual(reduce("/volume1/video/Films/A/a.mkv", "/media/net/nas/Films/A/a.mkv"), ("/volume1/video/", "/media/net/nas/"))
		self.assertEqual(reduce("D:\\Films\\A\\a.mkv", "/media/net/nas/Films/A/a.mkv"), ("D:\\", "/media/net/nas/"))
		self.assertEqual(reduce("/films/a.mkv", "/films/a.mkv"), ("/", "/"))

	def test_the_title_of_a_disc(self):
		"""A server names the folder of the title, the one inside or a file of it."""
		for path in ("/nfs/usb1/DVD/Film (2007)", "/nfs/usb1/DVD/Film (2007)/", "/nfs/usb1/DVD/Film (2007)/VIDEO_TS", "/nfs/usb1/DVD/Film (2007)/video_ts/VTS_01_1.VOB", "/nfs/usb1/DVD/Film (2007)/BDMV/index.bdmv"):
			self.assertEqual(view.discs.getTitlePath(path), "/nfs/usb1/DVD/Film (2007)", path)
		self.assertEqual(view.discs.getTitlePath("D:\\DVD\\Film\\VIDEO_TS\\VTS_01_1.VOB"), "D:\\DVD\\Film")
		self.assertEqual(view.discs.getTitlePath("/nfs/Film.mkv"), "/nfs/Film.mkv")

	def test_the_folder_of_a_disc_is_found(self):
		tree = {
			"/media/autofs": [("/media/autofs", ["one", "two"], []), ("/media/autofs/one", ["Film (2007)"], []), ("/media/autofs/one/Film (2007)", [], ["poster.jpg"]),
				("/media/autofs/two/DVD", ["Film (2007)"], ["a.mkv"])]
		}
		with mock.patch.object(view, "walk", lambda folder: tree.get(folder, [])), mock.patch.object(view, "join", posixpath.join), mock.patch.object(view.discs, "getDisc", lambda path: path == "/media/autofs/two/DVD/Film (2007)"):
			search = partial(view.DP_View.searchForLocalFile, None)
			self.assertEqual(search("Film (2007)"), "/media/autofs/two/DVD/Film (2007)")
			self.assertEqual(search("a.mkv"), "/media/autofs/two/DVD/a.mkv")
			self.assertIsNone(search("DVD"))
		self.assertEqual(view.DP_View.reduceMappings(None, "/home/nfs/usbshare1/DVD/Film (2007)", "/media/autofs/two/DVD/Film (2007)"), ("/home/nfs/usbshare1/", "/media/autofs/two/"))

	def test_cancel_takes_no_folder(self):
		screen = types.SimpleNamespace(myType="media", close=lambda *answer: self.assertEqual(answer, (None, "media")))
		selector.DPS_PathSelector.cancel(screen)


if __name__ == "__main__":
	unittest.main()
