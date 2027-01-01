# -*- coding: utf-8 -*-
"""Saving the settings of a server does not depend on who answers.

Before it saves, the screen asks plex.tv (or the server) for the identity of
the server, which is what remote playback finds it by. That was done on the
main loop and the answer was taken for granted: with plex.tv out of reach the
screen stood still for two attempts of 8 seconds or more, and then ended in an
exception, with the edit lost. A new server was counted before
asking, so the count was one ahead of the list from then on.

The blue key (a new token) and the yellow one (the token for this server, or the
folders of its sections) asked on the main loop as well.

Read in the code on 2026-12-19 and 2026-12-20. Saving was seen on a receiver
(SF8008, OpenATV 7.6.0 and 8.0.1, 2026-12-19); the keys were not.
"""
from __future__ import absolute_import

import unittest

try:
	from tests import helpers, plexmock
	from tests.plextvmock import PlexTv
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock
	from plextvmock import PlexTv

helpers.setup_environment()

import DreamPlex.DP_PlexLibrary as library
import DreamPlex.DP_Server as server

SIGN_IN, SERVERS = "/users/sign_in.xml", "/pms/servers"
ASKED, SIGNED_IN = ("GET", SERVERS, "token"), ("POST", SIGN_IN, None)
ACCOUNT = '<MediaContainer machineIdentifier="me"><Server machineIdentifier="one"/><Server name="no id"/><Server machineIdentifier="two"/></MediaContainer>'


class _Help(object):
	text = "help of the row"

	def setText(self, text):
		self.text = text


class _Session(object):

	def __init__(self):
		self.messages, self.mappings, self.signIns = [], [], []

	def openWithCallback(self, callback, screen, text=None, *args, **kwargs):
		if screen is server.DPS_SignIn:
			self.signIns.append(callback)
			return
		if screen is server.ChoiceBox:  # the last one is with the password, if there is one
			callback(kwargs["list"][-1 if len(kwargs["list"]) == 3 else 0])
			return
		assert screen is server.MessageBox, screen
		self.messages.append((text, callback))

	def open(self, screen, *args, **kwargs):
		if screen is server.DPS_Mappings:
			self.mappings.append(args)
		else:
			self.openWithCallback(None, screen, *args)


class _Settings(server.DPS_ServerConfig):
	"""The real settings screen, without the __init__ of the image's one."""

	def __init__(self, entry, newmode=0):
		self.session, self.help, self.closed = _Session(), _Help(), 0
		self.current, self.newmode, self.currentId = entry, newmode, 3

	def __getitem__(self, name):
		return {"help": self.help, "config": self}[name]

	def getCurrent(self):  # the row
		return "", None, _Help.text

	def close(self):
		self.closed += 1


class _Case(unittest.TestCase):

	def setUp(self):
		for owner, name in ((library, "HTTPSConnection"), (server, "runInThread"), (server.configfile, "save")):
			self.addCleanup(setattr, owner, name, getattr(owner, name))
		self.threads, self.writes = [], []
		server.runInThread = lambda work, onDone, screen=None: self.threads.append((work, onDone))
		server.configfile.save = lambda: self.writes.append(self.entry.name.value)
		library.HTTPSConnection = self.plextv = PlexTv()
		self.count = helpers.get_config().plugins.dreamplex.entriescount
		self.addCleanup(setattr, self.count, "value", self.count.value)
		self.count.value = 5

	def open(self, newmode=0, connectionType="2", **values):
		"""The settings of a server, with something changed and not saved."""
		values.setdefault("machineIdentifier", "stored")
		self.entry = helpers.make_server_config(connectionType=connectionType, **values)
		self.entry.name.value = "edited"
		self.screen = _Settings(self.entry, newmode)
		return self.screen

	def answer(self):
		"""The thread ends, and what it found reaches the main loop."""
		work, onDone = self.threads.pop(0)
		try:
			result, error = work(), None
		except Exception as e:
			result, error = None, e
		onDone(result, error)

	def saved(self, identity):
		"""Written once, all of it, and the screen is gone."""
		self.assertEqual((self.writes, self.screen.closed), (["edited"], 1))
		self.assertEqual(self.entry.machineIdentifier.value, identity)

	def says(self, expected):
		"""One message. The settings are saved when it is closed."""
		self.assertEqual((self.writes, self.screen.closed), ([], 0))
		self.assertEqual([expected in text for text, callback in self.screen.session.messages], [True], self.screen.session.messages)
		self.screen.session.messages[0][1](True)


class TestAServerOfPlexTv(_Case):

	def test_plex_tv_answers(self):
		self.plextv.answers[(SERVERS, "token")] = ACCOUNT
		self.open(myplexToken="token").keySave()
		self.answer()
		self.saved("me, one, two")
		self.assertEqual((self.plextv.asked, self.screen.session.messages), ([ASKED], []))

	def test_out_of_reach(self):
		self.open(myplexToken="token").keySave()
		self.answer()
		self.says("timed out")
		self.saved("stored")
		self.assertEqual(self.plextv.asked, [ASKED] * 2)

	def test_out_of_reach_before_there_is_a_token(self):
		# the library signs in by itself when it is made. Nobody answered, and
		# each further attempt would be 20 seconds on the main loop
		self.open(myplexUsername="someone", myplexPassword="made up").keySave()
		self.answer()
		self.says("timed out")
		self.saved("stored")
		self.assertEqual(self.plextv.asked.count(SIGNED_IN), 1)

	def test_the_first_sign_in(self):
		self.plextv.answers[(SIGN_IN, None)] = '<user id="7" authenticationToken="token"/>'
		self.plextv.answers[(SERVERS, "token")] = ACCOUNT
		self.open(myplexUsername="someone", myplexPassword="made up").keySave()
		self.answer()
		self.saved("me, one, two")
		self.assertEqual((self.plextv.asked, self.entry.myplexToken.value), ([SIGNED_IN, ASKED], "token"))

	def test_a_sign_in_that_is_refused_says_what_plex_tv_said(self):
		self.plextv.answers[(SIGN_IN, None)] = "<errors><error>Invalid email, username, or password.</error></errors>"
		self.open(myplexUsername="someone", myplexPassword="made up").keySave()
		self.answer()
		self.answer()  # and then what the blue key does
		self.says("Invalid email")
		self.saved("stored")

	def test_nothing_to_sign_in_with(self):
		# then the code is shown. EXIT there saves the rest
		self.open(myplexUsername="someone").keySave()
		self.answer()
		self.screen.session.signIns[0](None)
		self.saved("stored")
		self.assertNotIn(SIGNED_IN, self.plextv.asked)

	def test_signed_in_with_the_code(self):
		self.plextv.answers[(SERVERS, "token")] = ACCOUNT
		self.open().keySave()
		self.answer()
		self.screen.session.signIns[0]({"token": "token", "username": "someone", "id": 7})
		self.answer()
		self.saved("me, one, two")
		self.assertEqual((self.entry.myplexToken.value, self.entry.myplexTokenUsername.value, self.entry.myplexId.value), ("token", "someone", 7))

	def test_the_blue_key_without_a_password(self):
		self.open().keyBlue()
		self.screen.createSetup = lambda: None
		self.screen.session.signIns[0]({"token": "token", "username": "someone", "id": 7})
		self.assertEqual((self.entry.myplexToken.value, self.writes, self.screen.closed), ("token", [], 0))


class TestAServerAtHome(_Case):

	def setUp(self):
		_Case.setUp(self)
		self.mock = plexmock.MockPMS().start()
		self.addCleanup(self.mock.stop)

	def test_its_identity_is_stored(self):
		self.mock.add_xml("/", '<MediaContainer machineIdentifier="home"/>')
		self.open(connectionType="0", host=self.mock.host, port=self.mock.port).keySave()
		self.answer()
		self.saved("home")
		self.assertEqual(self.screen.session.messages, [])

	def test_one_that_does_not_say_who_it_is_keeps_the_stored_one(self):
		self.open(connectionType="0", host=self.mock.host, port=self.mock.port).keySave()
		self.answer()
		self.saved("stored")
		self.assertEqual(self.screen.session.messages, [])

	def test_with_the_account_for_the_first_time(self):
		# the server is asked with the token that has just come
		self.plextv.answers[(SIGN_IN, None)] = '<user id="7" authenticationToken="token"/>'
		self.mock.add_xml("/", '<MediaContainer machineIdentifier="home"/>')
		self.open(connectionType="0", host=self.mock.host, port=self.mock.port, localAuth=True,
			myplexUsername="someone", myplexPassword="made up").keySave()
		self.answer()
		self.saved("home")
		self.assertEqual((self.plextv.asked[0], self.entry.myplexToken.value), (SIGNED_IN, "token"))
		self.assertEqual([record["headers"].get("x-plex-token") for record in self.mock.requests], ["token"])

	def test_with_the_account_and_plex_tv_out_of_reach(self):
		self.mock.add_xml("/", '<MediaContainer machineIdentifier="home"/>')
		self.open(connectionType="0", host=self.mock.host, port=self.mock.port, localAuth=True,
			myplexUsername="someone", myplexPassword="made up").keySave()
		self.answer()
		self.says("timed out")
		self.saved("home")
		self.assertEqual(self.plextv.asked, [SIGNED_IN])


class TestAnotherAccount(_Case):
	"""
	The libraries were still those of the user before (openATV board, 2027-01-01, read in the code): with
	another name the old token stayed, and with the code the token for the server at home did.
	"""

	HERE = '<MediaContainer><Server localAddresses="127.0.0.1" accessToken="%s"/></MediaContainer>'

	def setUp(self):
		_Case.setUp(self)
		self.mock = plexmock.MockPMS().start()
		self.addCleanup(self.mock.stop)
		self.mock.add_xml("/", '<MediaContainer machineIdentifier="home"/>')
		self.plextv.answers[(SIGN_IN, None)] = '<user id="8" authenticationToken="new"/>'
		self.plextv.answers[(SERVERS, "new")] = self.HERE % "here new"
		self.plextv.answers[(SERVERS, "old")] = self.HERE % "here old"

	def openOld(self, username="Ann", **values):
		values = {**{"connectionType": "0", "localAuth": True, "myplexPassword": "made up", "myplexLocalToken": "here old", "myplexCurrentHomeUser": "child", "myplexCurrentHomeUserAccessToken": "of the child", "myplexCurrentHomeUserId": 9}, **values}
		screen = self.open(host=self.mock.host, port=self.mock.port, myplexToken="old", myplexTokenUsername="Ann", myplexUsername=username, myplexId=7, **values)
		screen.firstToken, screen.createSetup = "old", lambda: None
		return screen

	def tokens(self):
		return self.entry.myplexToken.value, self.entry.myplexLocalToken.value, self.entry.myplexCurrentHomeUser.value, self.entry.myplexCurrentHomeUserAccessToken.value

	def test_another_name_signs_in_again(self):
		self.openOld("Mum").keySave()
		self.answer()
		self.saved("home")
		self.assertEqual(self.tokens(), ("new", "here new", "", ""))
		self.assertEqual((self.entry.myplexTokenUsername.value, self.screen.closed), ("Mum", 1))
		self.assertNotIn(("GET", SERVERS, "old"), self.plextv.asked)

	def test_another_name_with_plex_tv(self):
		self.plextv.answers[(SERVERS, "new")] = ACCOUNT
		self.openOld("Mum", connectionType="2").keySave()
		self.answer()
		self.saved("me, one, two")
		self.assertEqual(self.tokens(), ("new", "", "", ""))

	def test_with_the_code(self):
		screen = self.openOld()
		screen.onSignedIn({"token": "new", "username": "Mum", "id": 8})
		self.assertEqual(self.tokens(), ("new", "", "", ""))
		screen.keySave()
		self.answer()
		self.saved("home")
		self.assertEqual(self.tokens(), ("new", "here new", "", ""))
		self.assertEqual([x["headers"].get("x-plex-token") for x in self.mock.requests], ["here new"])

	def test_a_token_entered_by_hand(self):
		screen = self.openOld()
		self.entry.myplexToken.value = "new"
		screen.keySave()
		self.answer()
		self.saved("home")
		self.assertEqual(self.tokens(), ("new", "here new", "", ""))

	def test_the_same_account_keeps_what_it_has(self):
		for username in ("Ann", "ann", ""):
			del self.writes[:]
			self.openOld(username).keySave()
			self.answer()
			self.saved("home")
			self.assertEqual(self.tokens(), ("old", "here old", "child", "of the child"))

	def test_the_same_account_signs_in_again(self):
		self.openOld().onSignedIn({"token": "new", "username": "Ann", "id": 7})
		self.assertEqual(self.tokens(), ("new", "here old", "child", "of the child"))

	def test_plex_tv_out_of_reach_keeps_the_local_token(self):
		self.plextv.answers.clear()
		self.openOld().keySave()
		self.answer()
		self.saved("home")
		self.assertEqual(self.tokens()[:2], ("old", "here old"))

	def test_a_token_for_the_server_alone_asks_nobody(self):
		self.openOld(accessToken="mine").keySave()
		self.answer()
		self.saved("home")
		self.assertEqual(self.plextv.asked, [])

	def test_from_outside_the_server_is_found_by_its_identity(self):
		self.plextv.answers[(SERVERS, "old")] = '<MediaContainer><Server localAddresses="192.0.2.1" accessToken="no"/><Server machineIdentifier="stored" localAddresses="192.0.2.2" accessToken="yes"/></MediaContainer>'
		self.openOld().keySave()
		self.answer()
		self.assertEqual(self.entry.myplexLocalToken.value, "yes")


class TestWhileItWaits(_Case):

	def test_the_request_is_not_on_the_main_loop(self):
		self.open(myplexToken="token").keySave()
		self.assertEqual((self.plextv.asked, len(self.threads), self.screen.help.text), ([], 1, "Loading..."))

	def test_the_colour_keys_do_nothing_more(self):
		self.open(newmode=1, myplexToken="token", localAuth=True).keySave()
		self.screen.useHomeUsers = True
		for key in (self.screen.keySave, self.screen.keyBlue, self.screen.keyYellow, self.screen.keyRed):
			key()
		self.assertEqual((len(self.threads), self.plextv.asked, self.screen.session.messages), (1, [], []))
		self.answer()
		self.says("timed out")
		self.saved("stored")
		self.assertEqual(self.count.value, 6)

	def test_exit_is_the_end_of_it(self):
		for answers in (False, True):
			if answers:
				self.plextv.answers[(SERVERS, "token")] = ACCOUNT
			screen = self.open(newmode=1, myplexToken="token")
			screen.keySave()
			messages = screen.session.messages
			screen.__dict__.clear()  # Screen.doClose() of the images, 6.4 to 8.0
			self.answer()
			self.assertEqual((self.writes, messages, self.count.value), ([], [], 5))
			self.assertEqual(self.entry.machineIdentifier.value, "stored")


class TestTheBlueKey(_Case):
	"""A new token, with the user and the password that are there."""

	def press(self, **values):
		self.open(myplexUsername="someone", myplexPassword="made up", **values).keyBlue()
		self.assertEqual((self.plextv.asked, len(self.threads), self.screen.help.text), ([], 1, "Loading..."))

	def test_plex_tv_answers(self):
		self.plextv.answers[(SIGN_IN, None)] = '<user id="7" authenticationToken="new"/>'
		self.press(myplexToken="old")
		self.answer()
		self.says("Signed in to plex.tv as someone.")
		self.assertEqual((self.writes, self.entry.myplexToken.value), (["edited"], "new"))

	def test_out_of_reach_with_a_token_and_without(self):
		# one attempt: without a token there were two, 20 seconds each
		for token in ("old", ""):
			del self.plextv.asked[:], self.writes[:]
			self.press(myplexToken=token)
			self.answer()
			self.says("timed out")
			self.assertEqual((self.plextv.asked, self.entry.myplexToken.value), ([SIGNED_IN], token))

	def test_exit_is_the_end_of_it(self):
		self.plextv.answers[(SIGN_IN, None)] = '<user id="7" authenticationToken="new"/>'
		self.press()
		messages = self.screen.session.messages
		self.screen.__dict__.clear()
		self.entry.myplexUsername.value = "before the edit"  # what the image does with EXIT
		self.answer()
		self.assertEqual((self.writes, messages, self.entry.myplexToken.value), ([], [], ""))


class TestTheYellowKey(_Case):

	def press(self, **values):
		self.open(connectionType="0", localAuth=True, myplexUsername="someone", myplexPassword="made up", **values).keyYellow()
		self.assertEqual((self.plextv.asked, len(self.threads), self.screen.help.text), ([], 1, "Loading..."))

	def ends(self, expected):
		"""One message, and the screen stays as it was."""
		self.answer()
		self.assertEqual([expected in text for text, callback in self.screen.session.messages], [True], self.screen.session.messages)
		self.assertEqual((self.writes, self.screen.closed, self.screen.help.text), ([], 0, _Help.text))

	def test_the_token_for_this_server(self):
		self.plextv.answers[(SIGN_IN, None)] = '<user id="7" authenticationToken="token"/>'
		self.plextv.answers[(SERVERS, "token")] = '<MediaContainer><Server localAddresses="127.0.0.1" accessToken="here"/></MediaContainer>'
		self.press()
		self.ends("The local token of someone is stored.")
		self.assertEqual(self.entry.myplexLocalToken.value, "here")

	def test_plex_tv_out_of_reach_with_a_token_and_without(self):
		for token, asked in (("token", [ASKED] * 2), ("", [SIGNED_IN])):
			del self.plextv.asked[:]
			self.press(myplexToken=token)
			self.ends("timed out")
			self.assertEqual((self.plextv.asked, self.entry.myplexLocalToken.value), (asked, ""))

	def test_the_folders_of_the_sections(self):
		mock = plexmock.MockPMS().start()
		self.addCleanup(mock.stop)
		screen = self.open(connectionType="0", host=mock.host, port=mock.port)
		screen.useMappings = True
		for expected in ([], ["/films/"]):  # a server that says nothing, and one that does
			if expected:
				mock.add_xml("/library/sections", '<MediaContainer><Directory><Location path="/films"/></Directory></MediaContainer>')
			screen.keyYellow()
			asked = len(mock.requests)
			self.answer()
			self.assertEqual((len(mock.requests) - asked, screen.session.mappings.pop()), (1, (3, expected)))
		self.assertEqual(screen.help.text, _Help.text)

	def test_exit_is_the_end_of_it(self):
		self.plextv.answers[(SERVERS, "token")] = '<MediaContainer><Server localAddresses="127.0.0.1" accessToken="here"/></MediaContainer>'
		self.press(myplexToken="token")
		messages = self.screen.session.messages
		self.screen.__dict__.clear()
		self.answer()
		self.assertEqual((messages, self.entry.myplexLocalToken.value), ([], ""))


class TestANewServer(_Case):
	"""The count says how many entries are read at the next start."""

	def test_it_counts_once_it_is_saved(self):
		self.open(newmode=1, myplexToken="token").keySave()
		self.answer()
		self.assertEqual(self.count.value, 5)
		self.says("timed out")
		self.assertEqual(self.count.value, 6)

	def test_it_counts_when_the_blue_key_saves_it(self):
		self.plextv.answers[(SIGN_IN, None)] = '<user id="7" authenticationToken="token"/>'
		self.open(newmode=1, myplexToken="old", myplexUsername="someone", myplexPassword="made up").keyBlue()
		self.answer()
		self.says("Signed in to plex.tv as someone.")
		self.assertEqual(self.count.value, 6)

	def test_one_that_was_there_does_not(self):
		self.plextv.answers[(SERVERS, "token")] = ACCOUNT
		self.open(myplexToken="token").keySave()
		self.answer()
		self.saved("me, one, two")
		self.assertEqual(self.count.value, 5)


if __name__ == "__main__":
	unittest.main()
