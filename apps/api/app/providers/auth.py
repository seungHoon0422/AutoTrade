"""인증 (D96·D109). 요청을 받아 고치는(헤더·서명 붙이기) 방식 하나로 증권사마다 다른 인증을 담는다.

- Secret: str·repr = "<hidden>". 값은 reveal()로만 꺼내고, reveal()은 이 파일 안에서만 부른다.
- OAuth2ClientCredentials(토스): 토큰 = 메모리 + 파일(0600) · 만료 10분 전 재발급 · 발급은 flock 잡고 파일을 다시
  읽은 뒤에만(두 프로세스·재시작이 서로 토큰을 끊지 않음) · 401(무효·만료·대체)이면 1번 재발급 후 1번 재시도.
- 키·토큰은 로그·예외 메시지에 넣지 않는다. 네트워크 라이브러리는 모른다(보내기는 http.py가 넘겨 준 함수로).
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Mapping, MutableMapping, Protocol

from .base import AuthFailed, Unavailable, dec

log = logging.getLogger(__name__)

# 토큰 발급 요청을 보내는 함수: (경로 템플릿, 폼) → 응답 JSON. ProviderHttp가 bind()로 넘겨 준다
FormPost = Callable[[str, Mapping[str, str]], Any]


class Secret:
    """비밀값. 문자열 포맷·repr로 새지 않는다."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "<hidden>"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return "<hidden>"

    def __bool__(self) -> bool:
        return bool(self._value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and other._value == self._value

    def __hash__(self) -> int:  # 같은 키인지 비교용(구성 캐시 키). 값 자체는 밖에 안 나간다
        return hash(("secret", self._value))


class Auth(Protocol):
    def bind(self, post: FormPost) -> None: ...  # 토큰 발급처럼 스스로 보내야 할 때 쓸 함수

    def apply(self, headers: MutableMapping[str, str]) -> None: ...  # 헤더·서명 붙이기

    def refresh(self, status: int, code: str | None) -> bool: ...  # 갱신했으면 True → 1회 재시도


class TokenStore(Protocol):
    def load(self) -> dict[str, Any] | None: ...

    def save_locked(self, issue: Callable[[], dict[str, Any]],
                    keep: Callable[[dict[str, Any] | None], bool]) -> dict[str, Any]: ...


class FileTokenStore:
    """data/{provider}/token.json (0600) + token.lock(flock). 락 → 다시 읽기 → keep이면 그대로, 아니면 issue 후 저장."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self.folder / "token.json"

    def load(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _write(self, tok: dict[str, Any]) -> None:
        tmp = self.path.with_suffix(f".tmp{os.getpid()}.{threading.get_ident()}")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(tok, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def save_locked(self, issue: Callable[[], dict[str, Any]],
                    keep: Callable[[dict[str, Any] | None], bool]) -> dict[str, Any]:
        with self._lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            with open(self.folder / "token.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    disk = self.load()  # 다른 스레드·프로세스가 방금 받았을 수 있다
                    if keep(disk):
                        return disk  # type: ignore[return-value]
                    tok = issue()
                    self._write(tok)
                    return tok
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)


class OAuth2ClientCredentials:
    """OAuth2 client credentials (토스). 토큰은 클라이언트당 하나라 발급을 한 곳(이 객체 + 파일 락)에 모은다."""

    def __init__(self, token_path: str, client_id: str, secret: Secret, store: TokenStore,
                 refresh_before_s: int = 600, revoked_codes: tuple[str, ...] = (),
                 clock: Callable[[], float] = time.time) -> None:
        self.token_path = token_path
        self.client_id = client_id
        self._secret = secret
        self.store = store
        self.refresh_before_s = refresh_before_s
        self.revoked_codes = revoked_codes
        self.clock = clock
        self._post: FormPost | None = None
        self._token: dict[str, Any] | None = None
        self._stale: str | None = None
        self._guard = threading.Lock()
        self.issued = 0  # 이 객체가 발급한 횟수 (테스트)

    def __repr__(self) -> str:
        return "OAuth2ClientCredentials(<hidden>)"

    def bind(self, post: FormPost) -> None:
        self._post = post

    def _valid(self, tok: dict[str, Any] | None) -> bool:
        if not tok or tok.get("client_id") != self.client_id or not tok.get("access_token"):
            return False
        if self._stale is not None and tok["access_token"] == self._stale:
            return False
        return float(tok.get("expires_at", 0)) - self.clock() > self.refresh_before_s

    def _issue(self) -> dict[str, Any]:
        if self._post is None:
            raise Unavailable("auth: not bound")
        body = self._post(self.token_path, {"grant_type": "client_credentials", "client_id": self.client_id,
                                            "client_secret": self._secret.reveal()})
        access = body.get("access_token") if isinstance(body, dict) else None
        expires_in = dec(body.get("expires_in")) if isinstance(body, dict) else None
        if not access or expires_in is None:
            raise AuthFailed("token: unexpected shape")
        self.issued += 1
        return {"access_token": access, "expires_at": self.clock() + float(expires_in), "client_id": self.client_id}

    def _access_token(self) -> str:
        tok = self._token
        if self._valid(tok):
            return tok["access_token"]  # type: ignore[index]
        with self._guard:
            if not self._valid(self._token):
                self._token = self.store.save_locked(self._issue, self._valid)
                self._stale = None
            return self._token["access_token"]  # type: ignore[index]

    def apply(self, headers: MutableMapping[str, str]) -> None:
        headers["Authorization"] = f"Bearer {self._access_token()}"

    def refresh(self, status: int, code: str | None) -> bool:
        """401 + 무효·만료·대체 코드면 지금 토큰을 버린다(파일에 더 새 토큰이 있으면 그것, 없으면 발급)."""
        if status != 401 or code not in self.revoked_codes:
            return False
        with self._guard:
            if self._token is not None:
                self._stale = self._token.get("access_token")
                self._token = None
        return True
