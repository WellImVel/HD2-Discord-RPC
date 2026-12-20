"""Необязательный вход в VRChat: нужен только ради картинки мира и максимума игроков (как в VRCX).

Используется неофициальный API VRChat (https://api.vrchat.cloud/api/1), его же использует VRCX. VRChat не даёт
по нему поддержки и просит не делать запросы слишком часто, поэтому программа:
- спрашивает мир один раз при входе в него и запоминает ответ;
- не хранит пароль: после входа остаётся только ключ сессии (куки) в %APPDATA%\\hd2_rpc\\vrc_session.json;
- представляется своим именем в User-Agent."""
import base64
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie

from .config import APP_VERSION, config_path

BASE = "https://api.vrchat.cloud/api/1"
USER_AGENT = "HD2RichPresence/%s (github.com/WellImVel/HD2-Discord-RPC)" % APP_VERSION
MIN_GAP = 2.0               # не чаще одного запроса мира раз в столько секунд
RETRY_AFTER = 300           # после неудачи тот же мир повторно не спрашиваем столько секунд
SESSION_COOKIES = ("auth", "twoFactorAuth")


def session_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "vrc_session.json")


class VRChatAPI:
    def __init__(self, base: str = BASE, path: str = ""):
        self.base = base
        self.path = path
        self.cookies = {}
        self.user = ""                      # имя в VRChat, пока вход подтверждён
        self.pending = []                   # какие коды 2FA ждёт VRChat
        self._worlds = {}                   # world_id -> (время, данные или None)
        self._inflight = set()
        self._last = 0.0
        self.lock = threading.Lock()
        self._load()

    # ---------- сеанс ----------
    def _file(self) -> str:
        return self.path or session_path()

    def _load(self) -> None:
        try:
            with open(self._file(), encoding="utf-8") as f:
                data = json.load(f)
            self.cookies = {k: v for k, v in (data.get("cookies") or {}).items() if k in SESSION_COOKIES}
            self.user = data.get("user", "") if self.cookies.get("auth") else ""
        except (OSError, ValueError):
            self.cookies, self.user = {}, ""

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._file()), exist_ok=True)
            with open(self._file(), "w", encoding="utf-8") as f:
                json.dump({"cookies": self.cookies, "user": self.user}, f)
        except OSError:
            pass

    def _forget(self) -> None:
        self.cookies, self.user, self.pending = {}, "", []
        try:
            os.remove(self._file())
        except OSError:
            pass

    @property
    def logged_in(self) -> bool:
        return bool(self.user and self.cookies.get("auth"))

    # ---------- запросы ----------
    def _request(self, method, path, body=None, basic=None):
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self.cookies:
            headers["Cookie"] = "; ".join("%s=%s" % kv for kv in self.cookies.items())
        if basic:
            raw = "%s:%s" % (urllib.parse.quote(basic[0], safe=""), urllib.parse.quote(basic[1], safe=""))
            headers["Authorization"] = "Basic " + base64.b64encode(raw.encode("utf-8")).decode("ascii")
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            resp = urllib.request.urlopen(req, timeout=15)
        except urllib.error.HTTPError as e:
            resp = e
        try:
            raw = resp.read()
            status = resp.status if hasattr(resp, "status") else resp.code
            for line in resp.headers.get_all("Set-Cookie") or []:
                jar = SimpleCookie()
                try:
                    jar.load(line)
                except Exception:
                    continue
                for name, morsel in jar.items():
                    if name in SESSION_COOKIES:
                        if morsel.value:
                            self.cookies[name] = morsel.value
                        else:
                            self.cookies.pop(name, None)
        finally:
            resp.close()
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            parsed = None
        return status, parsed

    def _finish(self, data):
        """Ответ /auth/user: либо пользователь, либо просьба ввести код 2FA."""
        if isinstance(data, dict) and data.get("requiresTwoFactorAuth"):
            self.pending = list(data["requiresTwoFactorAuth"])
            return {"status": "2fa", "methods": self.pending}
        if isinstance(data, dict) and data.get("id"):
            self.user = data.get("displayName") or data["id"]
            self.pending = []
            self._save()
            return {"status": "ok", "name": self.user}
        return {"status": "error", "message": "unexpected"}

    def login(self, username: str, password: str) -> dict:
        """Первый шаг входа. Пароль нигде не сохраняется."""
        with self.lock:
            self.cookies, self.user = {}, ""
            try:
                status, data = self._request("GET", "/auth/user", basic=(username, password))
            except (OSError, urllib.error.URLError) as e:
                return {"status": "error", "message": str(e)}
            if status == 401 or (isinstance(data, dict) and "error" in data):
                self.cookies = {}
                return {"status": "error", "message": "bad_credentials"}
            if status >= 400:
                return {"status": "error", "message": "http %d" % status}
            return self._finish(data)

    def verify(self, code: str) -> dict:
        """Второй шаг: код из приложения-аутентификатора, из письма или резервный код."""
        code = code.strip().replace(" ", "")
        if "emailOtp" in self.pending:
            path = "/auth/twofactorauth/emailotp/verify"
        elif code.isdigit() and len(code) == 6:
            path = "/auth/twofactorauth/totp/verify"
        else:
            path = "/auth/twofactorauth/otp/verify"          # резервный код вида xxxx-xxxx
        with self.lock:
            try:
                status, data = self._request("POST", path, body={"code": code})
                if status >= 400 or not (isinstance(data, dict) and data.get("verified")):
                    return {"status": "error", "message": "bad_code"}
                status, data = self._request("GET", "/auth/user")
            except (OSError, urllib.error.URLError) as e:
                return {"status": "error", "message": str(e)}
            return self._finish(data)

    def check(self) -> bool:
        """Проверяет, что сохранённый ключ сессии ещё действует."""
        if not self.cookies.get("auth"):
            return False
        with self.lock:
            try:
                status, data = self._request("GET", "/auth/user")
            except (OSError, urllib.error.URLError):
                return self.logged_in                       # сети нет: не разлогиниваем
            if isinstance(data, dict) and data.get("id"):
                self.user = data.get("displayName") or self.user or data["id"]
                self._save()
                return True
            if status in (401, 403) or (isinstance(data, dict) and data.get("requiresTwoFactorAuth")):
                self._forget()
            return self.logged_in

    def logout(self) -> None:
        with self.lock:
            try:
                self._request("PUT", "/logout")
            except (OSError, urllib.error.URLError):
                pass
            self._forget()

    # ---------- миры ----------
    def cached(self, world_id: str):
        """Данные мира из памяти или None (ничего не запрашивает)."""
        item = self._worlds.get(world_id)
        return item[1] if item else None

    def fetch_world(self, world_id: str, force: bool = False):
        """Спрашивает VRChat про мир (один раз, потом из памяти). Вызывать из фонового потока."""
        if not self.logged_in or not world_id.startswith("wrld_"):
            return None
        now = time.time()
        item = self._worlds.get(world_id)
        if item and (item[1] is not None or now - item[0] < RETRY_AFTER) and not force:
            return item[1]
        if world_id in self._inflight:
            return None
        self._inflight.add(world_id)
        try:
            wait = MIN_GAP - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            info = None
            try:
                status, data = self._request("GET", "/worlds/" + urllib.parse.quote(world_id, safe="_-"))
                if status in (401, 403):
                    with self.lock:
                        self._forget()
                elif isinstance(data, dict) and data.get("name"):
                    info = {"name": data.get("name") or "",
                            "image": data.get("imageUrl") or "",
                            "thumb": data.get("thumbnailImageUrl") or data.get("imageUrl") or "",
                            "capacity": int(data.get("capacity") or 0)}
            except (OSError, urllib.error.URLError, ValueError):
                info = None
            self._worlds[world_id] = (time.time(), info)
            return info
        finally:
            self._inflight.discard(world_id)

    def want(self, world_id: str) -> bool:
        """Стоит ли сейчас спрашивать про этот мир (нет ответа и не было недавней неудачи)."""
        if not self.logged_in or world_id in self._inflight:
            return False
        item = self._worlds.get(world_id)
        return item is None or (item[1] is None and time.time() - item[0] >= RETRY_AFTER)

    def fetch_world_async(self, world_id: str, done=None) -> None:
        if not self.want(world_id):
            return
        def work():
            info = self.fetch_world(world_id)
            if done:
                done(world_id, info)
        threading.Thread(target=work, daemon=True).start()


_client = None


def client() -> VRChatAPI:
    global _client
    if _client is None:
        _client = VRChatAPI()
    return _client
