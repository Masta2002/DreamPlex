"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Some of the code is from other plugins:
all credits to the coders :-)

DreamPlex Plugin is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 2 of the License, or
(at your option) any later version.

DreamPlex Plugin is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
"""
from json import dumps, loads
from time import time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from enigma import eTimer

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Screens.Screen import Screen

try:
	from Components.QRCode import QRCode
except ImportError:  # only openATV has it
	QRCode = None

from . import _
from .DPH_Common import getPlexHeader, getSslContext, getUUID, getVersion, printl2 as printl, runInThread


class SignInError(OSError):
	"""Its text says all, nothing was out of reach."""


class SignInWithCode:
	"""What the screen below needs of each way to sign in. All but getStatus() may block, so call it in a thread."""

	HOST = ""  # who is waited for

	def __init__(self):
		self.code = ""
		self.validUntil = 0

	def isExpired(self):
		return time() > self.validUntil

	def getStatus(self):
		"""@return: what stands below the code"""
		return _("Waiting for %s ...") % self.HOST

	def stop(self):
		"""The code is not needed any more."""


class PlexTvPin(SignInWithCode):
	"""
	Signs in to plex.tv without a password on the receiver: plex.tv hands out
	a code, the user enters it on the phone or the PC at plex.tv/link, and
	plex.tv then has the token. All of it blocks, so call it in a thread.
	"""

	HOST = "plex.tv"
	LINK = "https://plex.tv/link?pin=%s"

	def __init__(self):
		SignInWithCode.__init__(self)
		self.pinId = None

	def request(self):
		answer = self.ask("/api/v2/pins", method="POST")
		self.pinId = answer["id"]
		self.code = answer["code"].upper()
		self.validUntil = time() + int(answer.get("expiresIn") or 900)
		return self.code

	def getAccount(self):
		"""
		@return: None as long as nobody has entered the code, then a dict with
			token, username and id
		"""
		token = self.ask(f"/api/v2/pins/{self.pinId}").get("authToken")
		if not token:
			return None
		return self.getUser(token)

	def getUser(self, token):
		user = self.ask("/api/v2/user", token=token)
		return {"token": token, "username": user.get("username") or user.get("email") or user.get("title") or "", "id": int(user.get("id") or 0)}

	def ask(self, path, method="GET", token=None):
		headers = getPlexHeader(getUUID())
		headers["Accept"] = "application/json"
		if token:
			headers["X-Plex-Token"] = token
		request = Request(f"https://{self.HOST}{path}", data=b"" if method == "POST" else None, headers=headers, method=method)
		with urlopen(request, timeout=20, context=getSslContext(self.HOST)) as response:
			return loads(response.read().decode("UTF-8"))

	def getTitle(self):
		return _("Sign in to plex.tv")

	def getText(self, hasQRCode):
		if hasQRCode:
			return _("Scan the QR code with your phone or open plex.tv/link, sign in and enter this code:")
		return _("Open plex.tv/link on your phone or PC, sign in and enter this code:")

	def getLink(self):
		return self.LINK % self.code


class QuickConnectPin(SignInWithCode):
	"""The same for a Jellyfin server: whoever is signed in there already enters the code."""

	HOST = "Jellyfin"
	SECONDS = 600  # the server forgets the code then

	def __init__(self, library):
		SignInWithCode.__init__(self)
		self.library = library
		self.secret = None

	def ask(self, path, method="GET", body=None):
		library = self.library
		library.lastError = None
		headers = {"Content-Type": "application/json"} if body else None
		answer = library.request(library.getContentUrl(None, path), method, headers, body)[1]
		if answer is False:
			raise OSError(library.lastError)
		return library.read(answer)

	def request(self):
		try:
			answer = self.ask("/QuickConnect/Initiate", method="POST")
		except OSError as error:
			if "401" in str(error):  # what the server says when it is switched off
				raise SignInError(_("Quick Connect is switched off at the server.")) from error
			raise
		self.secret, self.code = answer["Secret"], answer["Code"]
		self.validUntil = time() + self.SECONDS
		return self.code

	def getAccount(self):
		if not self.ask(f"/QuickConnect/Connect?secret={self.secret}").get("Authenticated"):
			return None
		self.library.userName = ""  # it is the one who has entered the code
		account = self.ask("/Users/AuthenticateWithQuickConnect", method="POST", body=dumps({"Secret": self.secret}))
		return {"username": self.library.userName} if self.library.takeAccount(account) else None

	def getTitle(self):
		return "Quick Connect"

	def getText(self, hasQRCode):
		return _("Open Jellyfin on your phone or PC, choose Quick Connect in the menu of your user and enter this code:")

	def getLink(self):
		return self.library.getContentUrl(None, "/web/#/quickconnect")


class EmbyConnectPin(SignInWithCode):
	"""
	The same for an Emby server, over the service of Emby: the code belongs to
	an account there that is linked with a user of the server.
	"""

	HOST = "Emby Connect"
	ADDRESS = "https://connect.emby.media/service"
	LINK = "https://emby.media/pin"
	SECONDS = 900  # the service says itself when a code is too old, this is only if it does not

	def __init__(self, library):
		SignInWithCode.__init__(self)
		self.library = library
		self.account = None  # number and token at the service, the code is good for only one time

	def ask(self, path, values=None, headers=None):
		"""@param values: are sent to the service, None if something is only read"""
		body = urlencode(values).encode() if values else None
		request = Request(f"{self.ADDRESS}{path}", data=body, headers={"X-Application": f"DreamPlex/{getVersion()}", "Accept": "application/json", **(headers or {})})
		with urlopen(request, timeout=20, context=getSslContext("connect.emby.media")) as response:
			return loads(response.read().decode("UTF-8"))

	def request(self):
		self.code = str(self.ask("/pin", {"deviceId": getUUID()})["Pin"])
		self.validUntil = time() + self.SECONDS
		return self.code

	def isConfirmed(self):
		try:
			answer = self.ask(f"/pin?deviceId={quote(getUUID())}&pin={quote(self.code)}")
		except HTTPError as error:
			if error.code != 404:  # that is what a code gets that is not known any more
				raise
			answer = {"IsExpired": True}
		if answer.get("IsExpired"):
			self.validUntil = 0
		return bool(answer.get("IsConfirmed"))

	def getAccount(self):
		if self.account is None and self.isConfirmed():
			answer = self.ask("/pin/authenticate", {"deviceId": getUUID(), "pin": self.code})
			self.account = answer["UserId"], answer["AccessToken"]
			self.validUntil = time() + self.SECONDS  # nobody has to enter another code
		return self.signIn() if self.account else None

	def signIn(self):
		"""The service has a key for each server of the account, and the server gives its own token for it."""
		library, (number, token) = self.library, self.account
		library.lastError = None
		serverId = library.read(library.request(library.getContentUrl(None, "/System/Info/Public"))[1]).get("Id")
		if not serverId:
			raise SignInError(library.lastError or _("The server does not answer. Is it switched on, and are address and port right?"))
		servers = self.ask(f"/servers?userId={quote(number)}", headers={"X-Connect-UserToken": token})
		key = next((x["AccessKey"] for x in servers if str(x.get("SystemId")).lower() == serverId.lower()), None)
		if key is None:
			raise SignInError(_("This server is not linked with your Emby Connect account. That is done at the server, in the settings of the user."))
		answer = library.read(library.request(library.getContentUrl(None, f"/Connect/Exchange?format=json&ConnectUserId={quote(number)}"), extraHeaders=library.getHeadersWithToken(key))[1])
		if not answer.get("AccessToken"):
			raise SignInError(library.lastError)
		headers = library.getHeadersWithToken(answer["AccessToken"])
		user = library.read(library.request(library.getContentUrl(None, f"/Users/{answer['LocalUserId']}"), extraHeaders=headers)[1])
		library.userName = ""  # it is the one who has entered the code
		return {"username": library.userName} if library.takeAccount({"AccessToken": answer["AccessToken"], "User": {"Id": answer["LocalUserId"], "Name": user.get("Name")}}) else None

	def getTitle(self):
		return self.HOST

	def getText(self, hasQRCode):
		return _("Open emby.media/pin on your phone or PC, sign in with your Emby Connect account and enter this code:")

	def getLink(self):
		return self.LINK


class DPS_SignIn(Screen):
	"""
	For skinners: "Title", "key_red" and "key_green" (StaticText), "text" (what
	to do, several lines), "code" (four characters, as large as possible),
	"status" (one line) and, only if the image can draw it, "qrcode" (QRCode,
	a square of at least 250 pixels).
	"""

	skin = """
	<screen name="DPS_SignIn" position="center,center" size="800,430" title="plex.tv" resolution="1280,720">
		<widget name="text" position="30,20" size="740,120" font="Regular;24" halign="center" valign="center" />
		<widget name="code" position="30,150" size="740,120" font="Regular;90" halign="center" valign="center" foregroundColor="#00e69405" />
		<widget name="status" position="30,290" size="740,60" font="Regular;22" halign="center" valign="center" />
		<widget source="key_red" render="Label" position="30,375" size="200,40" font="Regular;22" foregroundColor="#00ffffff" backgroundColor="#009f1313" halign="center" valign="center" conditional="key_red" />
		<widget source="key_green" render="Label" position="240,375" size="200,40" font="Regular;22" foregroundColor="#00ffffff" backgroundColor="#001f771f" halign="center" valign="center" conditional="key_green" />
	</screen>"""

	skinWithQRCode = """
	<screen name="DPS_SignIn" position="center,center" size="960,430" title="plex.tv" resolution="1280,720">
		<widget name="qrcode" position="30,30" size="320,320" />
		<widget name="text" position="380,30" size="550,120" font="Regular;24" halign="center" valign="center" />
		<widget name="code" position="380,155" size="550,120" font="Regular;90" halign="center" valign="center" foregroundColor="#00e69405" />
		<widget name="status" position="380,290" size="550,60" font="Regular;22" halign="center" valign="center" />
		<widget source="key_red" render="Label" position="30,375" size="200,40" font="Regular;22" foregroundColor="#00ffffff" backgroundColor="#009f1313" halign="center" valign="center" conditional="key_red" />
		<widget source="key_green" render="Label" position="240,375" size="200,40" font="Regular;22" foregroundColor="#00ffffff" backgroundColor="#001f771f" halign="center" valign="center" conditional="key_green" />
	</screen>"""

	INTERVAL_MS = 3000

	def __init__(self, session, createPin=PlexTvPin):
		"""@param createPin: makes what has the code, a new one when it is too old"""
		self.createPin = createPin
		self.pin = createPin()
		if QRCode:
			self.skin = self.skinWithQRCode
		Screen.__init__(self, session)
		self.setTitle(self.pin.getTitle())
		if QRCode:
			self["qrcode"] = QRCode()
		self["text"] = Label(self.pin.getText(QRCode is not None))
		self["code"] = Label("")
		self["status"] = Label("")
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText(_("New code"))
		self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
			"cancel": self.keyCancel,
			"red": self.keyCancel,
			"green": self.requestCode
		}, -1)
		self.timer = eTimer()
		self.timer.callback.append(self.askForAccount)
		self.onFirstExecBegin.append(self.requestCode)
		self.onClose.append(self.timer.stop)
		self.onClose.append(self.stopPin)

	def showCode(self, code):
		self["code"].setText(code)
		if QRCode:
			self["qrcode"].setText(self.pin.getLink() if code else "")

	def stopPin(self):
		self.pin.stop()

	def requestCode(self):
		self.timer.stop()
		self.stopPin()
		self.showCode("")
		self["status"].setText(_("Loading..."))
		self.pin = pin = self.createPin()
		runInThread(pin.request, lambda code, error: self.onCode(pin, error), screen=self)

	def onCode(self, pin, error):
		if pin is self.pin:  # else a newer one was asked for
			if error is None:
				self.showCode(pin.code)
				self["status"].setText(pin.getStatus())
				self.timer.start(self.INTERVAL_MS, True)
			else:
				self.showError(error)

	def askForAccount(self):
		pin = self.pin
		if pin.isExpired():
			self.requestCode()
		else:
			runInThread(pin.getAccount, lambda account, error: self.onAccount(pin, account, error), screen=self)

	def onAccount(self, pin, account, error):
		if pin is self.pin:
			if account:
				self.close(account)
			else:
				if error is not None:  # the next answer may come through
					self.showError(error)
				self.timer.start(self.INTERVAL_MS, True)

	def showError(self, error):
		printl(f"{self.pin.HOST}: {error}", self, "W")
		self["status"].setText(str(error) if isinstance(error, SignInError) else _("Could not reach %s:\n%s") % (self.pin.HOST, error))

	def keyCancel(self):
		self.close(None)
