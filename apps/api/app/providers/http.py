"""공급자 공통 HTTP (D97·D110). 네트워크 라이브러리(httpx)는 이 파일에만 둔다.

- 허용 경로 = Route(method, 경로 템플릿, 한도 그룹) 목록. 밖이면 네트워크 전에 실패(프로그래머 오류).
  경로 인자는 `^[0-9A-Za-z._-]{1,12}$`만(외부 호출 대상은 목록을 거친 코드만, D76).
- 한도: 그룹별 토큰 버킷(문서 × 0.8). 429면 Retry-After까지 그 그룹 정지, 재시도 없음 → RateLimited.
- timeout 8초. GET만 네트워크 오류·502/503/504에 0.5초 뒤 1회 재시도 → 그래도 실패면 Unavailable.
- 401이면 Auth.refresh가 True일 때 1회 재시도, 또 실패면 AuthFailed. 그 밖 오류는 공급자가 준 errors()로 중립 예외.
- 로그에는 경로 템플릿·상태·requestId만(키·토큰·쿼리 값 0).
"""
from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Literal, Mapping, Sequence

import httpx

from .auth import Auth
from .base import AuthFailed, ProviderError, RateLimited, Unavailable, dec

log = logging.getLogger(__name__)

PATH_ARG = re.compile(r"^[0-9A-Za-z._-]{1,12}$")
RETRY_STATUS = (502, 503, 504)
RETRY_WAIT_S = 0.5

# 오류 응답 → 중립 예외. (상태, 응답 본문 JSON 또는 None) → ProviderError
ErrorMap = Callable[[int, Any], ProviderError]


@dataclass(frozen=True)
class Route:
    method: Literal["GET", "POST"]
    template: str  # "/api/v1/stocks/{symbol}/investor-trading"
    group: str  # 한도 그룹


class ForbiddenRoute(AssertionError):
    """허용 경로 밖 호출 시도. 네트워크 전에 막힌다(코드 실수라 AssertionError 계열)."""


class _Bucket:
    """그룹 하나의 토큰 버킷. 429면 Retry-After까지 막힘."""

    def __init__(self, rate: float, sleep: Callable[[float], None]) -> None:
        self.rate = rate
        self.tokens = max(rate, 1.0)
        self.sleep = sleep
        self.at = time.monotonic()
        self.blocked_until = 0.0
        self.lock = threading.Lock()

    def take(self) -> None:
        with self.lock:
            now = time.monotonic()
            if now < self.blocked_until:
                raise RateLimited("rate_limited", self.blocked_until - now)
            self.tokens = min(max(self.rate, 1.0), self.tokens + (now - self.at) * self.rate)
            self.at = now
            if self.tokens < 1:
                self.sleep((1 - self.tokens) / self.rate)
                self.tokens = 1.0
                self.at = time.monotonic()
            self.tokens -= 1

    def block(self, seconds: float) -> None:
        with self.lock:
            self.blocked_until = max(self.blocked_until, time.monotonic() + seconds)


def _body(res: httpx.Response) -> Any:
    try:
        return res.json()
    except ValueError:
        return None


def error_code(body: Any) -> str | None:
    """{"error": {"code": ...}} 또는 {"error": "invalid_client"}에서 코드."""
    if not isinstance(body, dict):
        return None
    err = body.get("error")
    if isinstance(err, dict):
        code = err.get("code")
        return code if isinstance(code, str) else None
    return err if isinstance(err, str) else None


def _request_id(body: Any) -> str | None:
    err = body.get("error") if isinstance(body, dict) else None
    rid = err.get("requestId") if isinstance(err, dict) else None
    return rid if isinstance(rid, str) else None


class ProviderHttp:
    def __init__(self, base_url: str, auth: Auth, routes: Sequence[Route], rates: Mapping[str, float],
                 errors: ErrorMap, timeout_s: float = 8.0, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._routes = {(r.method, r.template): r for r in routes}
        self._buckets = {g: _Bucket(rate, sleep) for g, rate in rates.items()}
        missing = {r.group for r in routes} - set(self._buckets)
        if missing:
            raise ValueError(f"rates missing for {sorted(missing)}")
        self._errors = errors
        self._sleep = sleep
        self._client = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)
        self.auth = auth
        auth.bind(self._post_form)

    def __repr__(self) -> str:
        return "ProviderHttp(<hidden>)"

    def _route(self, method: str, template: str) -> Route:
        route = self._routes.get((method, template))
        if route is None:
            raise ForbiddenRoute(f"{method} {template}")
        return route

    @staticmethod
    def _path(template: str, path_args: Mapping[str, str]) -> str:
        for value in path_args.values():
            if not isinstance(value, str) or not PATH_ARG.match(value):
                raise ForbiddenRoute("path argument")
        path = template.format(**path_args)
        if "{" in path:
            raise ForbiddenRoute("path argument missing")
        return path

    def get(self, template: str, path_args: Mapping[str, str] | None = None,
            params: Mapping[str, str] | None = None) -> Any:
        route = self._route("GET", template)
        path = self._path(template, path_args or {})
        bucket = self._buckets[route.group]
        authed_retry = False
        net_retry = False
        while True:
            bucket.take()
            headers: dict[str, str] = {}
            self.auth.apply(headers)
            try:
                res = self._client.get(path, params=dict(params or {}), headers=headers)
            except httpx.HTTPError as e:
                if not net_retry:
                    net_retry = True
                    self._sleep(RETRY_WAIT_S)
                    continue
                raise Unavailable(f"{template}: {type(e).__name__}") from None
            if res.status_code in RETRY_STATUS and not net_retry:
                net_retry = True
                self._sleep(RETRY_WAIT_S)
                continue
            if res.status_code == 200:
                body = _body(res)
                if body is None:
                    raise Unavailable(f"{template}: not json")
                return body
            body = _body(res)
            code = error_code(body)
            if res.status_code == 401 and not authed_retry and self.auth.refresh(401, code):
                authed_retry = True
                continue
            raise self._fail(template, res, body, bucket)

    def _post_form(self, template: str, form: Mapping[str, str]) -> Any:
        """토큰 발급 같은 POST 한 번. 재시도 없음(발급이 겹치면 서로 끊음)."""
        route = self._route("POST", template)
        bucket = self._buckets[route.group]
        bucket.take()
        try:
            res = self._client.post(template, data=dict(form))
        except httpx.HTTPError as e:
            raise Unavailable(f"{template}: {type(e).__name__}") from None
        body = _body(res)
        if res.status_code == 200 and body is not None:
            return body
        raise self._fail(template, res, body, bucket)

    def _fail(self, template: str, res: httpx.Response, body: Any, bucket: _Bucket) -> ProviderError:
        log.warning("provider %s failed: %s request=%s", template, res.status_code, _request_id(body))
        if res.status_code == 429:
            wait = dec(res.headers.get("Retry-After"))
            seconds = float(wait) if wait is not None and wait > 0 else 1.0
            bucket.block(seconds)
            return RateLimited(f"{template}: 429", seconds)
        if res.status_code in (401, 403):
            return AuthFailed(f"{template}: {res.status_code}")
        if res.status_code in RETRY_STATUS or res.status_code >= 500:
            return Unavailable(f"{template}: {res.status_code}")
        return self._errors(res.status_code, body)
