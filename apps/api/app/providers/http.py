"""공급자 공통 HTTP (D97·D110). 네트워크 라이브러리(httpx)는 이 파일에만 둔다.

- 허용 경로 = Route(method, 경로 템플릿, 한도 그룹) 목록. 밖이면 네트워크 전에 실패(프로그래머 오류).
  경로 인자는 `^[0-9A-Za-z._-]{1,12}$`만(외부 호출 대상은 목록을 거친 코드만, D76).
- 한도: 그룹별 최소 간격(1 ÷ 문서 한도 × 0.8). 처음에 몰아 쓰지 않는다(버킷 용량 1: 시작 직후 1초 몰림으로 429가 났음).
  공급자가 edge(매 초의 소수 구간)를 주면 그 구간엔 보내지 않고 끝까지 기다린다(토스: 초가 바뀐 직후 429, D130).
  429면 Retry-After(없으면 0.5·1초 백오프)만큼 그 그룹을 멈추고, 기다림이 3초 이하면 같은 요청을 최대 2회 다시 → 그래도면 RateLimited.
  serial 그룹(차트처럼 여러 페이지를 받는 것)은 요청 하나씩 순서대로.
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
RATE_RETRIES = 2  # 429 다시 시도 횟수
RATE_BACKOFF_S = (0.5, 1.0)  # Retry-After가 없을 때
RATE_MAX_WAIT_S = 3.0  # 이보다 오래 기다려야 하면 기다리지 않고 RateLimited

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
    """그룹 하나의 최소 간격(용량 1 토큰 버킷). 429면 Retry-After까지 막힘.
    edge = (시작, 끝) 벽시계 초의 소수 구간: 그 안이면 끝까지 기다렸다 보낸다(상대 한도 창이 바뀌는 순간 피하기, D130)."""

    def __init__(self, rate: float, sleep: Callable[[float], None], serial: bool = False,
                 edge: tuple[float, float] | None = None, wall: Callable[[], float] = time.time) -> None:
        self.rate = rate
        self.tokens = 1.0
        self.sleep = sleep
        self.edge = edge
        self.wall = wall
        self.at = time.monotonic()
        self.blocked_until = 0.0
        self.lock = threading.Lock()
        # serial이면 요청 하나가 끝날 때까지 같은 그룹 다음 요청이 기다린다
        self.inflight = threading.Lock() if serial else None

    def take(self) -> None:
        with self.lock:
            now = time.monotonic()
            if now < self.blocked_until:
                wait = self.blocked_until - now
                if wait > RATE_MAX_WAIT_S:
                    raise RateLimited("rate_limited", wait)
                self.sleep(wait)
                self.tokens = 0.0
                self.at = time.monotonic()
                now = self.at
            self.tokens = min(1.0, self.tokens + (now - self.at) * self.rate)
            self.at = now
            if self.tokens < 1:
                self.sleep((1 - self.tokens) / self.rate)
                self.tokens = 1.0
                self.at = time.monotonic()
            wait = edge_wait(self.edge, self.wall())
            if wait > 0:
                self.sleep(wait)
                self.at = time.monotonic()
            self.tokens -= 1

    def block(self, seconds: float) -> None:
        with self.lock:
            self.blocked_until = max(self.blocked_until, time.monotonic() + seconds)


def edge_wait(edge: tuple[float, float] | None, wall: float) -> float:
    """벽시계 wall(초)이 매 초의 edge 구간(시작 > 끝이면 초를 넘어 감싸는 구간) 안이면 끝까지 남은 초, 밖이면 0."""
    if edge is None:
        return 0.0
    start, end = edge
    frac = wall % 1.0
    inside = start <= frac < end if start <= end else (frac >= start or frac < end)
    return (end - frac) % 1.0 if inside else 0.0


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
                 sleep: Callable[[float], None] = time.sleep, serial: Sequence[str] = (),
                 edge: tuple[float, float] | None = None, wall: Callable[[], float] = time.time) -> None:
        self._routes = {(r.method, r.template): r for r in routes}
        self._buckets = {g: _Bucket(rate, sleep, g in serial, edge, wall) for g, rate in rates.items()}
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
        if bucket.inflight is None:
            return self._get(template, path, params, bucket)
        with bucket.inflight:
            return self._get(template, path, params, bucket)

    def _get(self, template: str, path: str, params: Mapping[str, str] | None, bucket: _Bucket) -> Any:
        authed_retry = False
        net_retry = False
        rate_retry = 0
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
            err = self._fail(template, res, body, bucket, backoff=RATE_BACKOFF_S[min(rate_retry, len(RATE_BACKOFF_S) - 1)])
            if isinstance(err, RateLimited) and rate_retry < RATE_RETRIES and err.retry_after <= RATE_MAX_WAIT_S:
                rate_retry += 1  # 막힌 시간은 다음 take()가 기다린다
                continue
            raise err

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

    def _fail(self, template: str, res: httpx.Response, body: Any, bucket: _Bucket,
              backoff: float = 1.0) -> ProviderError:
        if res.status_code == 429:  # 한도 헤더를 같이 남겨 원인(우리 간격 vs 상대 쪽)을 가린다 (D130)
            h = res.headers
            log.warning("provider %s failed: 429 request=%s code=%s remaining=%s/%s retry_after=%s", template,
                        _request_id(body), error_code(body), h.get("x-ratelimit-remaining"), h.get("x-ratelimit-limit"),
                        h.get("Retry-After"))
        else:
            log.warning("provider %s failed: %s request=%s", template, res.status_code, _request_id(body))
        if res.status_code == 429:
            wait = dec(res.headers.get("Retry-After"))
            seconds = float(wait) if wait is not None and wait > 0 else backoff
            bucket.block(seconds)
            return RateLimited(f"{template}: 429", seconds)
        if res.status_code in (401, 403):
            return AuthFailed(f"{template}: {res.status_code}")
        if res.status_code in RETRY_STATUS or res.status_code >= 500:
            return Unavailable(f"{template}: {res.status_code}")
        return self._errors(res.status_code, body)
