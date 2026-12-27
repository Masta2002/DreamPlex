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
from hmac import compare_digest
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from secrets import randbelow
from threading import Lock, Thread
from time import time
from urllib.parse import parse_qs, urlsplit

from . import _
from .DP_SignIn import PlexTvPin, SignInError, SignInWithCode
from .DPH_Common import fireAndForget, getMyIp, printl2 as printl


class WebSignIn(SignInWithCode):
	"""
	Name and password are entered on a page that the receiver itself shows to
	the browser of a phone or a PC. The page is there only as long as the
	screen with its address is open, only for the local network, and only for
	who enters the code from the screen. The password is neither kept nor
	written to the log.
	"""

	PORT = 8099  # else any free one
	SECONDS = 900
	TRIES = 5  # with a wrong code
	LIMIT = 4096  # bytes of an answer, nobody has a longer password
	STYLE = "body{font:18px sans-serif;background:#1f2326;color:#eee;max-width:26em;margin:2em auto;padding:0 1em}input,button{font:inherit;box-sizing:border-box;width:100%;padding:.6em;margin:.3em 0 1em;border-radius:.3em;border:1px solid #666}button{background:#e5a00d;border:0;color:#111}.error{color:#ff8a80}"

	def __init__(self, library, name):
		"""@param name: what the page says it is for"""
		SignInWithCode.__init__(self)
		self.HOST = _("phone or PC")
		self.library = library
		self.name = name
		self.httpd = None
		self.isStopped = False
		self.address = ""
		self.account = None
		self.tries = 0
		self.lock = Lock()

	# for the screen

	def request(self):
		handler = type("Handler", (PageHandler, ), {"page": self})
		self.code = f"{randbelow(1000000):06d}"
		self.validUntil = time() + self.SECONDS
		with self.lock:
			if not self.isStopped:  # else the screen was closed at once
				try:
					self.httpd = ThreadingHTTPServer(("", self.PORT), handler)
				except OSError:  # another program has the port
					self.httpd = ThreadingHTTPServer(("", 0), handler)
				self.address = f"http://{getMyIp()}:{self.httpd.server_address[1]}"
				Thread(target=self.httpd.serve_forever, daemon=True).start()
				printl(f"the page to sign in is open: {self.address}", self, "I")
		return self.code

	def stop(self):
		fireAndForget(self.closePage)  # that waits for the thread of the page

	def closePage(self):
		with self.lock:
			self.isStopped = True
			httpd, self.httpd = self.httpd, None
		if httpd is not None:
			httpd.shutdown()
			httpd.server_close()

	def getAccount(self):
		if self.isBlocked():
			raise SignInError(_("Too many wrong codes. The green key makes a new one."))
		return self.account

	def getTitle(self):
		return _("Sign in: %s") % self.name

	def getText(self, hasQRCode):
		return _("Open the address on the bottom on your phone or PC in the home network and enter this code:")

	def getStatus(self):
		return self.address

	def getLink(self):
		return f"{self.address}/?code={self.code}"

	# for the page

	def isBlocked(self):
		return self.tries >= self.TRIES

	def takeAnswer(self, values):
		"""@param values: dict of what was entered. @return: error or "", then there is an account"""
		with self.lock:  # one after the other, or the tries are no limit
			if self.isBlocked() or self.isExpired() or self.account is not None:
				error = _("This page is no longer valid.")
			elif not compare_digest(values.get("code", "").strip().encode(), self.code.encode()):
				self.tries += 1
				error = _("The code is wrong.")
			elif not values.get("name", "").strip():
				error = _("The user name is missing.")
			else:
				error = self.signIn(values["name"].strip(), values.get("password", ""))
		return error

	def signIn(self, name, password):
		try:
			self.account = self.getAccountFor(name, password)
			error = "" if self.account else _("The server does not take the name or the password of the user.")
		except (OSError, ValueError) as e:
			error = str(e)
		printl(f"signed in over the page: {self.account is not None}", self, "I")
		return error

	def getAccountFor(self, name, password):
		"""@return: dict with the name of the user, None if the server does not take what was entered"""
		library = self.library
		library.lastError = None
		with library.signInLock:
			library.userName = name
			library.askForToken(password)
		if library.lastError:
			raise SignInError(library.lastError)
		return {"username": library.userName} if library.token else None

	def getPage(self, values, error=""):
		def field(label, name, kind, more=""):
			value = f' value="{escape(values.get(name, ""), quote=True)}"' if kind != "password" else ""
			return f'<label>{escape(label)}<input name="{name}" type="{kind}"{value} {more}></label>'

		if self.account is not None:
			body = f"<p>{escape(_('Signed in as %s.') % self.account['username'])}</p><p>{escape(_('You can close this page.'))}</p>"
		else:
			fields = "".join((
				field(_("Code on the television"), "code", "text", 'inputmode="numeric" autocomplete="off" required'),
				field(_("User name"), "name", "text", 'autocapitalize="none" autocorrect="off" required'),
				field(_("Password"), "password", "password")
			))
			body = f'<p class="error">{escape(error)}</p><form method="post" action="/">{fields}<button>{escape(_("Sign in"))}</button></form>'
		return f'<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DreamPlex</title><style>{self.STYLE}</style></head><body><h2>DreamPlex: {escape(self.name)}</h2>{body}</body></html>'


class PlexTvWebSignIn(WebSignIn):
	"""The same for the account at plex.tv."""

	def getAccountFor(self, name, password):
		library = self.library
		library.lastError = None
		library.g_myplex_username, library.g_myplex_password = name, password
		token = library.getNewMyPlexToken()
		if library.lastError:
			raise SignInError(library.lastError)
		return PlexTvPin().getUser(token) if token else None


class PageHandler(BaseHTTPRequestHandler):
	"""Shows the page and hands over what was entered."""

	page = None
	timeout = 15  # seconds, for a browser that says nothing
	server_version, sys_version = "DreamPlex", ""

	def isAllowed(self):
		return ip_address(self.client_address[0]).is_private

	def do_GET(self):
		parts = urlsplit(self.path)
		if not self.isAllowed():
			self.send_error(403)
		elif parts.path != "/":
			self.send_error(404)
		else:
			self.answer(self.page.getPage({"code": parse_qs(parts.query).get("code", [""])[0]}))

	def do_POST(self):
		length = self.headers.get("Content-Length") or ""
		if not self.isAllowed():
			self.send_error(403)
		elif not length.isdecimal() or int(length) > self.page.LIMIT:
			self.send_error(400)
		else:
			values = {x: y[0] for x, y in parse_qs(self.rfile.read(int(length)).decode("utf-8", "replace")).items()}
			self.answer(self.page.getPage(values, self.page.takeAnswer(values)))

	def answer(self, text):
		data = text.encode()
		self.send_response(200)
		for name, value in (
			("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
			("X-Frame-Options", "DENY"), ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
		):
			self.send_header(name, value)
		self.end_headers()
		self.wfile.write(data)

	def log_message(self, *args):
		"""The code is in the address."""
