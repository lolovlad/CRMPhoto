import httpx

from app.storage.local import LocalStore


class APIError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class APIClient:
    def __init__(self, store: LocalStore) -> None:
        self.store = store
        self.http = httpx.Client(timeout=40.0)

    @property
    def base(self) -> str:
        return self.store.session()["api_base"].rstrip("/")

    def set_base(self, url: str) -> None:
        current = self.store.session()
        self.store.save_session(
            access_token=current["access_token"],
            refresh_token=current["refresh_token"],
            api_base=url.rstrip("/"),
            profile=current["profile"],
        )

    def request(self, method: str, path: str, *, retry: bool = True, **kwargs):
        session = self.store.session()
        headers = dict(kwargs.pop("headers", {}))
        if session["access_token"]:
            headers["Authorization"] = f"Bearer {session['access_token']}"
        response = self.http.request(method, f"{self.base}{path}", headers=headers, **kwargs)
        if response.status_code == 401 and retry and session["refresh_token"] and path != "/auth/refresh":
            self.refresh()
            return self.request(method, path, retry=False, headers=headers, **kwargs)
        if response.status_code >= 400:
            raise APIError(_message(response), response.status_code)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def refresh(self) -> None:
        session = self.store.session()
        response = self.http.post(f"{self.base}/auth/refresh", json={"refresh_token": session["refresh_token"]})
        if response.status_code >= 400:
            self.store.clear_session()
            raise APIError("Сессия истекла. Войдите снова.", 401)
        body = response.json()
        self.store.save_session(
            access_token=body["access_token"],
            refresh_token=body["refresh_token"],
            api_base=session["api_base"],
            profile=session["profile"],
        )

    def login(self, identifier: str, password: str) -> dict:
        body = self.request("POST", "/auth/login", json={"identifier": identifier, "password": password}, retry=False)
        self._store_tokens(body)
        profile = self.request("GET", "/users/me")
        self._store_tokens(body, profile)
        return profile

    def register(self, payload: dict) -> dict:
        body = self.request("POST", "/auth/register", json=payload, retry=False)
        self._store_tokens(body)
        profile = self.request("GET", "/users/me")
        self._store_tokens(body, profile)
        return profile

    def logout(self) -> None:
        token = self.store.session()["refresh_token"]
        try:
            if token:
                self.request("POST", "/auth/logout", json={"refresh_token": token}, retry=False)
        finally:
            self.store.clear_session()

    def _store_tokens(self, body: dict, profile: dict | None = None) -> None:
        session = self.store.session()
        self.store.save_session(
            access_token=body["access_token"],
            refresh_token=body["refresh_token"],
            api_base=session["api_base"],
            profile=profile if profile is not None else session["profile"],
        )

    def cached(self, key: str, loader):
        try:
            payload = loader()
        except APIError:
            cached = self.store.get_cache(key)
            if cached is not None:
                return cached
            raise
        self.store.put_cache(key, payload)
        return payload


def _message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except Exception:
        return "Сервер вернул непонятный ответ"
    detail = body.get("detail", "Ошибка запроса")
    if isinstance(detail, list):
        return "; ".join(str(item.get("msg", item)) for item in detail)
    return str(detail)
