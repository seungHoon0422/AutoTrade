"""토스증권 Open API 연결 (S10b, D92·D96·D97). 토스를 부르는 코드는 이 파일 한 곳에만 둔다.

- 키: TOSS_CLIENT_ID·TOSS_CLIENT_SECRET — 환경변수 먼저, 없으면 apps/api/.env (os.environ에 넣지 않음). 키·토큰은 로그 0.
- 토큰: 메모리 + data/toss/token.json(0600). 만료 10분 전이면 재발급. 발급은 flock(token.lock)을 잡고 파일을 다시 읽은
  뒤에만(→ 두 프로세스·재시작이 서로 토큰을 끊지 않음). 401(invalid/expired/revoked)이면 1번 재발급 후 1번 재시도.
- 허용 경로(ALLOWED) 밖은 네트워크 전에 TossForbidden. 시세 읽기만, 계좌 헤더 없음. 쿼리 값은 이 모듈 상수만.
- 한도: 그룹별 토큰 버킷(문서 × 0.8), 호출당 8초, 429면 Retry-After까지 그 그룹 멈춤·재시도 없음.
- 응답 모양은 문서 기준(S10b.arch 0절). 키가 아직 없어 실호출로 확인하지 못했다 → 읽는 쪽을 넉넉하게 두고 첫 실호출 때 맞춘다.
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

import httpx
from dotenv import dotenv_values  # requirements에 이미 있음(새 의존성 아님)

log = logging.getLogger(__name__)

API_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = API_DIR / ".env"
DEFAULT_DATA_DIR = API_DIR / "data" / "toss"

HOST = "https://openapi.tossinvest.com"
TOKEN_PATH = "/oauth2/token"
# 이 집합 밖 경로는 부르지 않는다 (D97). 계좌·체결 쪽 경로는 글자로도 두지 않는다(테스트로 막음)
ALLOWED: frozenset[tuple[str, str]] = frozenset({
    ("POST", TOKEN_PATH),
    ("GET", "/api/v1/rankings"),
    ("GET", "/api/v1/prices"),
    ("GET", "/api/v1/stocks"),
    ("GET", "/api/v1/candles"),
})
GROUP = {
    TOKEN_PATH: "AUTH",
    "/api/v1/rankings": "RANKING",
    "/api/v1/prices": "MARKET_DATA",
    "/api/v1/stocks": "STOCK",
    "/api/v1/candles": "MARKET_DATA_CHART",
}
RATE = {"RANKING": 4.0, "MARKET_DATA": 12.0, "MARKET_DATA_CHART": 16.0, "STOCK": 4.0, "AUTH": 1.0}  # 문서 × 0.8 /s
TIMEOUT_S = 8.0
REFRESH_BEFORE_S = 600  # 만료 10분 전이면 재발급
BATCH = 200  # prices·stocks 한 번에 최대
TOKEN_ERRORS = ("invalid-token", "expired-token", "token-revoked")

Country = Literal["KR", "US"]
RankKind = Literal["MARKET_TRADING_AMOUNT", "MARKET_TRADING_VOLUME", "TOP_GAINERS", "TOP_LOSERS"]
RANK_KINDS: tuple[str, ...] = ("MARKET_TRADING_AMOUNT", "MARKET_TRADING_VOLUME", "TOP_GAINERS", "TOP_LOSERS")
DURATION = "1d"  # 상승·하락이 realtime 불가라 넷 다 1d (D94)


class TossError(Exception):
    """토스 호출 실패 전부(네트워크, 4xx·5xx, 모양 틀림)."""


class TossForbidden(TossError):
    """허용 경로 밖 호출 시도. 네트워크 전에 막힌다."""


@dataclass(frozen=True)
class RankItem:
    rank: int
    symbol: str
    last: float
    base: float | None
    change_rate: float | None  # 소수 비율(0.0125 = 1.25%)
    volume: float | None
    amount: float | None


@dataclass(frozen=True)
class RankingResult:
    ranked_at: str | None
    items: list[RankItem]


@dataclass(frozen=True)
class Price:
    last: float
    timestamp: str | None


RawCandle = tuple[str, float | None, float | None, float | None, float, float | None]


def credentials(env_path: Path = ENV_PATH) -> tuple[str, str] | None:
    """(client_id, secret). 환경변수 먼저, 없으면 .env 파일. 둘 중 하나라도 비면 None."""
    cid = os.environ.get("TOSS_CLIENT_ID", "").strip()
    secret = os.environ.get("TOSS_CLIENT_SECRET", "").strip()
    if not (cid and secret) and env_path.exists():
        values = dotenv_values(env_path)
        cid = cid or (values.get("TOSS_CLIENT_ID") or "").strip()
        secret = secret or (values.get("TOSS_CLIENT_SECRET") or "").strip()
    return (cid, secret) if cid and secret else None


class _Bucket:
    """그룹 하나의 토큰 버킷. 429면 Retry-After까지 막힘."""

    def __init__(self, rate: float, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
        self.rate = rate
        self.tokens = rate
        self.clock = clock
        self.sleep = sleep
        self.at = clock()
        self.blocked_until = 0.0
        self.lock = threading.Lock()

    def take(self) -> None:
        with self.lock:
            now = self.clock()
            if now < self.blocked_until:
                raise TossError("rate_limited")
            self.tokens = min(self.rate, self.tokens + (now - self.at) * self.rate)
            self.at = now
            if self.tokens < 1:
                wait = (1 - self.tokens) / self.rate
                self.sleep(wait)
                self.tokens = 1.0
                self.at = self.clock()
            self.tokens -= 1

    def block(self, seconds: float) -> None:
        with self.lock:
            self.blocked_until = max(self.blocked_until, self.clock() + seconds)


def _result(body: Any) -> Any:
    """응답 감싸개가 있으면 벗긴다({"result": ...} / {"data": ...})."""
    if isinstance(body, dict):
        for key in ("result", "data"):
            if key in body and isinstance(body[key], (dict, list)):
                return body[key]
    return body


def _num(value: Any) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return None if n != n else n


def _rows(body: Any, *keys: str) -> list[dict[str, Any]]:
    body = _result(body)
    if isinstance(body, list):
        return [r for r in body if isinstance(r, dict)]
    if isinstance(body, dict):
        for key in keys:
            if isinstance(body.get(key), list):
                return [r for r in body[key] if isinstance(r, dict)]
    raise TossError("unexpected_shape")


class TossClient:
    """한 사용자 키로 시세 읽기 (D92: 자기 키 시세는 자기에게만). transport는 테스트용 가짜를 넣는다."""

    def __init__(
        self,
        client_id: str,
        secret: str,
        data_dir: Path = DEFAULT_DATA_DIR,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client_id = client_id
        self._secret = secret
        self.data_dir = data_dir
        self.clock = clock
        self._http = httpx.Client(base_url=HOST, timeout=TIMEOUT_S, transport=transport)
        self._buckets = {g: _Bucket(r, time.monotonic, sleep) for g, r in RATE.items()}
        self._token: dict[str, Any] | None = None
        self._token_lock = threading.Lock()
        self.issued = 0  # 이 객체가 발급한 횟수 (테스트)

    def __repr__(self) -> str:  # 키·토큰이 로그·예외에 안 나가게
        return "TossClient(<hidden>)"

    # ---- 토큰 ---------------------------------------------------------------
    @property
    def _token_file(self) -> Path:
        return self.data_dir / "token.json"

    def _valid(self, tok: dict[str, Any] | None) -> bool:
        return bool(tok) and tok.get("client_id") == self.client_id and tok.get("expires_at", 0) - self.clock() > REFRESH_BEFORE_S  # type: ignore[union-attr]

    def _read_file(self) -> dict[str, Any] | None:
        try:
            return json.loads(self._token_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write_file(self, tok: dict[str, Any]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._token_file.with_suffix(f".tmp{os.getpid()}")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(tok, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self._token_file)

    def _access_token(self, stale: str | None = None) -> str:
        """유효한 토큰. stale이 주어지면(401) 그 토큰은 버린다: 파일에 더 새 토큰이 있으면 그것, 없으면 발급."""
        tok = self._token
        if stale is None and self._valid(tok):
            return tok["access_token"]  # type: ignore[index]
        with self._token_lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            with open(self.data_dir / "token.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    disk = self._read_file()  # 다른 스레드·프로세스가 방금 받았을 수 있다
                    if self._valid(disk) and disk["access_token"] != stale:  # type: ignore[index]
                        self._token = disk
                        return disk["access_token"]  # type: ignore[index]
                    self._token = self._issue()
                    self._write_file(self._token)
                    return self._token["access_token"]
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    def _issue(self) -> dict[str, Any]:
        self._buckets["AUTH"].take()
        try:
            res = self._http.post(
                TOKEN_PATH,
                data={"grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self._secret},
            )
        except httpx.HTTPError as e:
            raise TossError(f"token: {type(e).__name__}") from None
        if res.status_code != 200:
            log.warning("toss token failed: %s", res.status_code)
            raise TossError(f"token {res.status_code}")
        body = _result(res.json())
        access, expires_in = body.get("access_token"), _num(body.get("expires_in"))
        if not access or expires_in is None:
            raise TossError("token: unexpected_shape")
        self.issued += 1
        return {"access_token": access, "expires_at": self.clock() + expires_in, "client_id": self.client_id}

    # ---- 호출 ---------------------------------------------------------------
    def _get(self, path: str, params: dict[str, Any]) -> Any:
        if ("GET", path) not in ALLOWED:
            raise TossForbidden(path)
        bucket = self._buckets[GROUP[path]]
        token = self._access_token()
        for attempt in (0, 1):
            bucket.take()
            try:
                res = self._http.get(path, params=params, headers={"Authorization": f"Bearer {token}"})
            except httpx.HTTPError as e:
                raise TossError(f"{path}: {type(e).__name__}") from None
            if res.status_code == 401 and attempt == 0 and any(code in res.text for code in TOKEN_ERRORS):
                token = self._access_token(stale=token)  # 1번 재발급 후 1번 재시도
                continue
            if res.status_code == 429:
                bucket.block(_num(res.headers.get("Retry-After")) or 1.0)
                raise TossError(f"{path}: 429")
            if res.status_code != 200:
                log.warning("toss %s failed: %s", path, res.status_code)
                raise TossError(f"{path}: {res.status_code}")
            try:
                return res.json()
            except ValueError:
                raise TossError(f"{path}: not json") from None
        raise TossError(f"{path}: 401")

    def rankings(self, market: Country, kind: str, count: int = 100) -> RankingResult:
        if market not in ("KR", "US") or kind not in RANK_KINDS:
            raise TossForbidden(kind)
        body = self._get("/api/v1/rankings", {"type": kind, "marketCountry": market, "duration": DURATION, "count": min(count, 100)})
        inner = _result(body)
        ranked_at = inner.get("rankedAt") if isinstance(inner, dict) else None
        items = []
        for r in _rows(body, "rankings", "items"):
            price = r.get("price") if isinstance(r.get("price"), dict) else r
            last = _num(price.get("lastPrice"))
            symbol = str(r.get("symbol", "")).strip()
            if last is None or not symbol:
                continue
            items.append(RankItem(
                rank=int(_num(r.get("rank")) or len(items) + 1),
                symbol=symbol,
                last=last,
                base=_num(price.get("basePrice")),
                change_rate=_num(price.get("changeRate")),
                volume=_num(r.get("tradingVolume")),
                amount=_num(r.get("tradingAmount")),
            ))
        return RankingResult(ranked_at=ranked_at, items=items)

    def prices(self, symbols: list[str]) -> dict[str, Price]:
        if len(symbols) > BATCH:
            raise TossError("too many symbols")
        out: dict[str, Price] = {}
        for r in _rows(self._get("/api/v1/prices", {"symbols": ",".join(symbols)}), "prices", "items"):
            last = _num(r.get("lastPrice"))
            if last is not None and r.get("symbol"):
                out[str(r["symbol"])] = Price(last=last, timestamp=r.get("timestamp"))
        return out

    def stocks(self, symbols: list[str]) -> dict[str, float]:
        """상장주식수(sharesOutstanding)만 쓴다."""
        if len(symbols) > BATCH:
            raise TossError("too many symbols")
        out: dict[str, float] = {}
        for r in _rows(self._get("/api/v1/stocks", {"symbols": ",".join(symbols)}), "stocks", "items"):
            n = _num(r.get("sharesOutstanding"))
            if n is not None and n > 0 and r.get("symbol"):
                out[str(r["symbol"])] = n
        return out

    def candles_1d(self, symbol: str, count: int) -> list[RawCandle]:
        """최신 먼저로 오는 일봉을 오름차순으로 바꿔 낸다. 거래대금은 없다."""
        body = self._get("/api/v1/candles", {"symbol": symbol, "interval": "1d", "count": min(count, 200)})
        out: list[RawCandle] = []
        for r in _rows(body, "candles", "items"):
            day = str(r.get("date") or r.get("timestamp") or "")[:10]
            close = _num(r.get("closePrice", r.get("close")))
            if len(day) != 10 or close is None:
                continue
            out.append((day, _num(r.get("openPrice", r.get("open"))), _num(r.get("highPrice", r.get("high"))),
                        _num(r.get("lowPrice", r.get("low"))), close, _num(r.get("volume"))))
        return sorted(out, key=lambda c: c[0])


_CLIENT: TossClient | None = None
_CLIENT_LOCK = threading.Lock()


def toss_client() -> TossClient | None:
    """앱 하나에 하나(토큰을 메모리에 둔다). 키가 없으면 None → 화면은 '연결 필요' (외부 호출 0)."""
    global _CLIENT
    creds = credentials()
    if creds is None:
        return None
    with _CLIENT_LOCK:
        if _CLIENT is None or _CLIENT.client_id != creds[0]:
            _CLIENT = TossClient(*creds)
        return _CLIENT
