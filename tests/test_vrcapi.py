import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import _path  # noqa: F401
from hd2rpc import vrcapi
from hd2rpc.vrcapi import VRChatAPI

USER, PASSWORD = "me@example.com", "p@ss w/rd:1"
WORLD = "wrld_3448f7e4-79a7-4115-a44c-e6221174969f"
LOG = []


class Fake(BaseHTTPRequestHandler):
    two_factor = True

    def log_message(self, *a):
        pass

    def send(self, code, obj, cookies=()):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(body)

    def cookies(self):
        return dict(p.strip().split("=", 1) for p in self.headers.get("Cookie", "").split(";") if "=" in p)

    def record(self):
        LOG.append((self.command, self.path, self.headers.get("User-Agent", "")))

    def do_GET(self):
        self.record()
        ck = self.cookies()
        if self.path == "/api/1/auth/user":
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Basic "):
                raw = base64.b64decode(auth[6:]).decode()
                u, p = (urllib.parse.unquote(x) for x in raw.split(":", 1))
                if (u, p) != (USER, PASSWORD):
                    return self.send(401, {"error": {"message": "Invalid Username/Email or Password"}})
                if self.two_factor:
                    return self.send(200, {"requiresTwoFactorAuth": ["totp", "otp"]}, ["auth=authcookie_tmp; Path=/"])
                return self.send(200, {"id": "usr_1", "displayName": "Tester"}, ["auth=authcookie_ok; Path=/"])
            if ck.get("auth") and (ck.get("twoFactorAuth") or not self.two_factor):
                return self.send(200, {"id": "usr_1", "displayName": "Tester"})
            return self.send(200, {"requiresTwoFactorAuth": ["totp"]}) if ck.get("auth") else self.send(401, {"error": {}})
        if self.path == "/api/1/worlds/" + WORLD:
            if not ck.get("auth"):
                return self.send(401, {"error": {}})
            return self.send(200, {"name": "The Black Cat", "imageUrl": "https://x/img", "capacity": 40,
                                   "thumbnailImageUrl": "https://x/thumb"})
        if self.path.startswith("/api/1/worlds/"):
            return self.send(404, {"error": {"message": "not found"}})
        self.send(404, {})

    def do_POST(self):
        self.record()
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/api/1/auth/twofactorauth/totp/verify":
            if body.get("code") == "123456":
                return self.send(200, {"verified": True}, ["twoFactorAuth=tf_ok; Path=/"])
            return self.send(400, {"verified": False})
        self.send(404, {})

    def do_PUT(self):
        self.record()
        self.send(200, {})


class VRCApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/api/1" % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        del LOG[:]
        Fake.two_factor = True
        vrcapi.MIN_GAP = 0
        self.path = os.path.join(tempfile.mkdtemp(), "vrc_session.json")
        self.api = VRChatAPI(self.base, self.path)

    def test_full_login_with_2fa_and_session_file(self):
        r = self.api.login(USER, PASSWORD)
        self.assertEqual(r, {"status": "2fa", "methods": ["totp", "otp"]})
        self.assertFalse(self.api.logged_in)
        self.assertEqual(self.api.verify("999999")["status"], "error")
        r = self.api.verify("123 456")
        self.assertEqual(r, {"status": "ok", "name": "Tester"})
        self.assertTrue(self.api.logged_in)
        text = open(self.path, encoding="utf-8").read()
        self.assertNotIn(PASSWORD, text)                         # пароль нигде не хранится
        self.assertNotIn(USER, text)
        self.assertTrue(all("HD2RichPresence/" in ua for _m, _p, ua in LOG), LOG)
        again = VRChatAPI(self.base, self.path)                  # перезапуск программы
        self.assertTrue(again.logged_in and again.user == "Tester")
        self.assertTrue(again.check())

    def test_login_without_2fa(self):
        Fake.two_factor = False
        self.assertEqual(self.api.login(USER, PASSWORD)["status"], "ok")

    def test_wrong_password(self):
        r = self.api.login(USER, "nope")
        self.assertEqual(r["status"], "error")
        self.assertFalse(self.api.logged_in)
        self.assertFalse(os.path.exists(self.path))

    def test_world_cached_and_not_repeated(self):
        Fake.two_factor = False
        self.api.login(USER, PASSWORD)
        del LOG[:]
        info = self.api.fetch_world(WORLD)
        self.assertEqual(info, {"name": "The Black Cat", "image": "https://x/img",
                                "thumb": "https://x/thumb", "capacity": 40})
        self.assertEqual(self.api.fetch_world(WORLD), info)
        self.assertEqual(self.api.cached(WORLD), info)
        self.assertEqual(len([1 for _m, p, _u in LOG if "/worlds/" in p]), 1)

    def test_failed_world_not_retried_immediately(self):
        Fake.two_factor = False
        self.api.login(USER, PASSWORD)
        other = "wrld_00000000-0000-0000-0000-000000000000"
        del LOG[:]
        self.assertIsNone(self.api.fetch_world(other))
        self.assertIsNone(self.api.fetch_world(other))
        self.assertFalse(self.api.want(other))
        self.assertEqual(len(LOG), 1)

    def test_not_logged_in_makes_no_requests(self):
        self.assertIsNone(self.api.fetch_world(WORLD))
        self.assertEqual(LOG, [])

    def test_logout_removes_session(self):
        Fake.two_factor = False
        self.api.login(USER, PASSWORD)
        self.assertTrue(os.path.exists(self.path))
        self.api.logout()
        self.assertFalse(self.api.logged_in or os.path.exists(self.path))


if __name__ == "__main__":
    unittest.main()
