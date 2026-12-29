"""Minimal HTTPS-only Alertmanager webhook forwarder.

The destination is supplied at runtime through ALERT_WEBHOOK_URL. No URL or
credential is stored in the repository. Redirects are deliberately rejected.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

DESTINATION = os.environ.get("ALERT_WEBHOOK_URL", "").strip()
parsed = urlsplit(DESTINATION)
if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
    raise SystemExit("ALERT_WEBHOOK_URL must be an absolute HTTPS URL without userinfo or fragment")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirect)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/alerts":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_048_576:
                self.send_error(413)
                return
            payload = self.rfile.read(length)
            json.loads(payload)
            request = Request(
                DESTINATION,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with OPENER.open(request, timeout=5) as response:
                if not 200 <= response.status < 300:
                    self.send_error(502)
                    return
            self.send_response(204)
            self.end_headers()
        except (ValueError, json.JSONDecodeError):
            self.send_error(400)
        except (HTTPError, URLError, TimeoutError, OSError):
            self.send_error(502)

    def log_message(self, format, *args):
        # Do not log payloads, destination URLs, or request headers.
        return


ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
