# -*- coding: utf-8 -*-
"""What helps with a log somebody has posted: times, threads, the way to an error, and lines of a sensible length."""
import threading
import unittest
from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DPH_Common as common
import DreamPlex.DP_Environment as environment
from Components.config import config


class TestTheLog(unittest.TestCase):

	def setUp(self):
		self.lines = []
		for patch in (mock.patch.object(config.plugins.dreamplex.debugMode, "value", True), mock.patch.object(common.logFile, "write", lambda dmode, out: self.lines.append((dmode, out))), mock.patch("builtins.print")):
			patch.start()
			self.addCleanup(patch.stop)

	def test_a_long_line_is_cut_after_its_secrets_are_gone(self):
		common.printl2("x" * (common.LONGEST_LINE - 14) + " token=verysecret " + "y" * 99)
		self.assertNotIn("very", self.lines[0][1])
		self.assertTrue(self.lines[0][1].endswith("letters)"))

	def test_an_error_is_not_cut(self):
		common.printl2("x" * 9999, None, "E")
		self.assertEqual(len(self.lines[0][1]), 9999)

	def test_the_name_of_the_thread(self):
		common.printl2("here")
		thread = threading.Thread(target=common.printl2, args=("there",), name="Pictures")
		thread.start()
		thread.join()
		self.assertEqual([x[1] for x in self.lines], ["here", "[Pictures] there"])

	def test_the_way_to_an_error(self):
		def work():
			raise KeyError("token=verysecret")

		with mock.patch.object(common, "reactor", None):
			common.runInThread(work, lambda result, error: None)
		errors = [x[1] for x in self.lines if x[0] == "E"]
		self.assertEqual(len(errors), 1)
		self.assertIn("in work", errors[0])
		self.assertNotIn("very", errors[0])

	def test_no_connection_is_nothing_unknown(self):
		def work():
			raise OSError("no route")

		with mock.patch.object(common, "reactor", None):
			common.runInThread(work, lambda result, error: None)
		self.assertEqual([x for x in self.lines if x[0] == "E"], [])

	def test_the_settings_at_the_start(self):
		"""Each of them has to be there already: an unknown one kept the plugin from opening."""
		with mock.patch.object(environment, "getBoxResolution", lambda: "FHD"), mock.patch.object(environment, "getBoxInformation", lambda: "box"):
			environment.environment.logSettings()
		self.assertTrue(any("playerService" in x[1] for x in self.lines))

	def test_how_long_it_took(self):
		with mock.patch.object(common, "WORTH_A_LINE", -1), mock.patch.object(common, "reactor", mock.Mock(callFromThread=lambda call, *args: call(*args))):
			done = threading.Event()
			common.runInThread(lambda: 1, lambda result, error: done.set())
			self.assertTrue(done.wait(5))
			for thread in [x for x in threading.enumerate() if x is not threading.current_thread() and x.daemon]:
				thread.join(1)
		text = " ".join(x[1] for x in self.lines)
		self.assertRegex(text, r"\[\w+.test_how_long_it_took\] DPH_Common::runInThread -> \d+ ms in the background")
		self.assertRegex(text, r"test_how_long_it_took: the interface waited \d+ ms")


if __name__ == "__main__":
	unittest.main()
