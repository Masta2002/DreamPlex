"""A Jellyfin or Emby server for the offline tests: answers what a test has laid down and keeps what it was asked."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from json import dumps, loads
from threading import Thread
from urllib.parse import parse_qs, urlsplit


class MediaBrowserMock:

	def __init__(self):
		self.answers = {}  # (method, path): what json makes of it, bytes, a number as the status, "cut" to hang up, or a callable(request)
		self.requests = []
		mock = self

		class Handler(BaseHTTPRequestHandler):
			def answer(self):
				parts, length = urlsplit(self.path), int(self.headers.get("Content-Length") or 0)
				request = {"method": self.command, "path": parts.path, "query": {x: y[0] for x, y in parse_qs(parts.query).items()}, "headers": dict(self.headers.items()), "body": self.readBody(length)}
				mock.requests.append(request)
				answer = mock.answers.get((self.command, parts.path), 404)
				answer = answer(request) if callable(answer) else answer
				if answer == "cut":
					self.close_connection = True
					return
				status, answer = (answer, b"") if isinstance(answer, int) else (200, answer if isinstance(answer, bytes) else dumps(answer).encode())
				self.send_response(status)
				self.send_header("Content-Length", str(len(answer)))
				self.end_headers()
				self.wfile.write(answer)

			def readBody(self, length):
				body = self.rfile.read(length).decode()
				isForm = self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded")
				return {x: y[0] for x, y in parse_qs(body).items()} if isForm else loads(body) if body else None

			do_GET = do_HEAD = do_POST = do_DELETE = answer

			def log_message(self, *args):
				pass

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.port = self.server.server_address[1]
		Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

	def get(self, path, answer):
		self.answers[("GET", path)] = answer

	def post(self, path, answer):
		self.answers[("POST", path)] = answer

	def asked(self, path):
		return [x for x in self.requests if x["path"] == path]

	def close(self):
		self.server.shutdown()
		self.server.server_close()
