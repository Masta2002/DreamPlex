# -*- coding: utf-8 -*-
"""Only what DreamPlex has loaded itself is deleted."""
import os
import shutil
import tempfile
import unittest

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

from DreamPlex.DP_CleanUp import StoredFiles

LOADED = {
	StoredFiles.POSTERS: ["plex_1_poster_195x268_v2.jpg", "plex_2_poster_122x183_v2.jpg"],
	StoredFiles.BANNERS: ["plex_1_banner_396x73_v2.jpg"],
	StoredFiles.BACKDROPS: ["plex_1_backdrop_1280x720_v2.jpg"],
	StoredFiles.VIDEOS: ["plex_1_backdrop_1280x720_v2.m1v"],
}
OTHERS = ["holiday.jpg", "my_poster_.jpg", "film.mkv", "homeUsers"]


class TestTheFolders(unittest.TestCase):

	def setUp(self):
		self.media, self.cache = tempfile.mkdtemp(), tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.media)
		self.addCleanup(shutil.rmtree, self.cache)
		for name in sum(LOADED.values(), OTHERS):
			self.write(self.media, name)
		for name in ("sections.cache", "mountMappings"):
			self.write(self.cache, name)

	def write(self, folder, name):
		with open(os.path.join(folder, name), "w") as handle:
			handle.write("12345")

	def test_each_kind_with_its_size(self):
		files = StoredFiles(self.media, self.cache).getFiles()
		for kind, names in LOADED.items():
			self.assertEqual(sorted(os.path.basename(x[0]) for x in files[kind]), names)
		self.assertEqual(files[StoredFiles.LISTS], [(os.path.join(self.cache, "sections.cache"), 5)])

	def test_the_rest_stays(self):
		stored = StoredFiles(self.media, self.cache)
		for files in stored.getFiles().values():
			self.assertEqual(stored.delete(files), 0)
		self.assertEqual(sorted(os.listdir(self.media)), sorted(OTHERS))
		self.assertEqual(os.listdir(self.cache), ["mountMappings"])
		self.assertEqual(stored.delete([(os.path.join(self.media, "gone"), 1)]), 0)

	def test_a_folder_that_is_not_there(self):
		self.assertEqual(sum(len(x) for x in StoredFiles("/no/such", "/no/such").getFiles().values()), 0)


if __name__ == "__main__":
	unittest.main()
