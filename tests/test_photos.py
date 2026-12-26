# -*- coding: utf-8 -*-
"""A library with photos: what is in an album, and where the pictures come from."""
import unittest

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


if __name__ == "__main__":
	unittest.main()
