# -*- coding: utf-8 -*-
"""A library with photos: what is in an album, and where the pictures come from."""
import unittest
from unittest import mock

try:
	from tests import helpers, plexmock
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock

helpers.setup_environment()

import DreamPlex.DP_Photos as photos

ALBUM = """<MediaContainer size="4" totalSize="4">
	<Directory key="/library/metadata/5/children" title="Rome"/>
	<Photo ratingKey="1" title="Sea" thumb="/library/metadata/1/thumb/2"><Media><Part key="/library/parts/7/file.jpg"/></Media></Photo>
	<Photo ratingKey="2" title="Hill" thumb="/library/metadata/2/thumb/3"/>
	<Video ratingKey="3" title="Clip"/>
</MediaContainer>"""


class TestAnAlbum(unittest.TestCase):

	def setUp(self):
		self.mock = plexmock.MockPMS().start()
		self.addCleanup(self.mock.stop)
		self.mock.add_xml("/library/sections/4/all", ALBUM)
		self.plex = helpers.make_plex_instance(host=self.mock.host, port=self.mock.port)

	def album(self):
		return photos.PhotoAlbum(self.plex, "http://%s/library/sections/4/all" % self.mock.address)

	def test_what_is_in_it(self):
		self.assertEqual(self.album().load(), [
			("[Rome]", "http://%s/library/metadata/5/children" % self.mock.address, None),
			("Sea", None, "/library/parts/7/file.jpg"),
			("Hill", None, "/library/metadata/2/thumb/3")])

	def test_the_server_makes_the_picture_as_large_as_the_screen(self):
		url = self.album().getPhotoUrl("/library/parts/7/file.jpg", 2560, 1440)
		self.assertTrue(url.startswith("http://%s/photo/:/transcode?url=" % self.mock.address), url)
		self.assertTrue(url.endswith("&width=2560&height=1440"), url)


class TestTheSlideShow(unittest.TestCase):

	def test_the_time_of_the_settings(self):
		entry = photos.config.plugins.dreamplex.photoSeconds
		self.assertEqual(entry.value, "6")
		self.addCleanup(setattr, entry, "value", entry.value)
		entry.value = "15"
		show = photos.DPS_Photo.__new__(photos.DPS_Photo)
		show.timer = mock.Mock()
		show.isRunning = False
		show.startTimer()
		show.timer.start.assert_not_called()
		show.isRunning = True
		show.startTimer()
		show.timer.start.assert_called_once_with(15000, True)


if __name__ == "__main__":
	unittest.main()
