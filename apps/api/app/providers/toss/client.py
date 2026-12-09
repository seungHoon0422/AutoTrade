"""토스증권 Open API 연결 표 (D92·D96·D97·D110·D114). 시세 읽기만 — 계좌·체결 경로는 글자로도 두지 않는다.

- 키: TOSS_CLIENT_ID·TOSS_CLIENT_SECRET (config.value로 읽음: 환경변수 → apps/api/.env). 키·토큰 로그 0.
- 주소: TOSS_BASE_URL은 https://openapi.tossinvest.com 또는 http://127.0.0.1:<포트>(로컬 가짜 서버)만, 밖이면 시작 실패.
- 허용 경로 = ROUTES(GET + 토큰 POST 1개). 한도 = 문서 × 0.8 (S11.arch 6절).
- 심볼: 우리 코드 ↔ 토스 심볼은 여기서만. 미국 클래스 주식 BRK-B ↔ BRK.B(첫 실호출 확인), 지수 KS11 ↔ KOSPI.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from .. import config
from ..auth import FileTokenStore, OAuth2ClientCredentials, Secret
from ..base import NotFound, ProviderError, Ref, Unavailable, Unsupported
from ..http import ProviderHttp, Route, error_code

HOST = "https://openapi.tossinvest.com"
LOCAL_BASE = re.compile(r"^http://127\.0\.0\.1:\d{2,5}$")
KEY_ID = "TOSS_CLIENT_ID"
KEY_SECRET = "TOSS_CLIENT_SECRET"
KEY_BASE_URL = "TOSS_BASE_URL"
DATA_DIR = config.DATA_DIR / "toss"

TOKEN_PATH = "/oauth2/token"
PRICES = "/api/v1/prices"
PRICE_LIMITS = "/api/v1/price-limits"
CANDLES = "/api/v1/candles"
STOCKS = "/api/v1/stocks"
STOCKS_ALL = "/api/v1/stocks/all"
WARNINGS = "/api/v1/stocks/{symbol}/warnings"
INVESTOR_TRADING = "/api/v1/stocks/{symbol}/investor-trading"
EXCHANGE_RATE = "/api/v1/exchange-rate"
CALENDAR_KR = "/api/v1/market-calendar/KR"
CALENDAR_US = "/api/v1/market-calendar/US"
RANKINGS = "/api/v1/rankings"
INDICATOR_PRICES = "/api/v1/market-indicators/prices"
INDICATOR_CANDLES = "/api/v1/market-indicators/{symbol}/candles"
ORDERBOOK = "/api/v1/orderbook"  # S12e (D124): 호가·체결은 머리 /prices와 같은 MARKET_DATA 버킷
TRADES = "/api/v1/trades"
# S12f (D125): 일별 동향 4종. 그룹 = 투자자별 매매와 같은 STOCK_TRADING_TREND(2026-12-09 실호출: 한도 헤더 10, 남은 수 공유)
PROGRAM_TRADES = "/api/v1/stocks/{symbol}/program-trades"
SHORT_SELLING = "/api/v1/stocks/{symbol}/short-selling"
CREDIT_TRADES = "/api/v1/stocks/{symbol}/credit-trades"
SECURITIES_LENDING = "/api/v1/stocks/{symbol}/securities-lending"
# S12g (D126): 섹터 목록·구성만. 순위·상세(한 줄 요약)·ETF 경로는 두지 않는다
SECTORS = "/api/v1/sectors"
SECTOR_STOCKS = "/api/v1/sectors/{sectorId}/stocks"

# 이 표 밖 경로는 부르지 않는다 (D97·D110)
ROUTES: tuple[Route, ...] = (
    Route("POST", TOKEN_PATH, "AUTH"),
    Route("GET", PRICES, "MARKET_DATA"),
    Route("GET", PRICE_LIMITS, "MARKET_DATA"),
    Route("GET", CANDLES, "MARKET_DATA_CHART"),
    Route("GET", STOCKS, "STOCK"),
    Route("GET", WARNINGS, "STOCK"),
    Route("GET", STOCKS_ALL, "STOCK_ALL"),
    Route("GET", INVESTOR_TRADING, "STOCK_TRADING_TREND"),
    Route("GET", EXCHANGE_RATE, "MARKET_INFO"),
    Route("GET", CALENDAR_KR, "MARKET_INFO"),
    Route("GET", CALENDAR_US, "MARKET_INFO"),
    Route("GET", RANKINGS, "RANKING"),
    Route("GET", INDICATOR_PRICES, "MARKET_INDICATOR"),
    Route("GET", INDICATOR_CANDLES, "MARKET_INDICATOR_CHART"),
    Route("GET", ORDERBOOK, "MARKET_DATA"),
    Route("GET", TRADES, "MARKET_DATA"),
    Route("GET", PROGRAM_TRADES, "STOCK_TRADING_TREND"),
    Route("GET", SHORT_SELLING, "STOCK_TRADING_TREND"),
    Route("GET", CREDIT_TRADES, "STOCK_TRADING_TREND"),
    Route("GET", SECURITIES_LENDING, "STOCK_TRADING_TREND"),
    Route("GET", SECTORS, "SECTOR"),
    Route("GET", SECTOR_STOCKS, "SECTOR"),
)
RATES = {  # 문서 /s × 0.8
    "AUTH": 1.0, "MARKET_DATA": 12.0, "MARKET_DATA_CHART": 16.0, "STOCK": 4.0, "STOCK_ALL": 0.8,
    "STOCK_TRADING_TREND": 8.0, "MARKET_INFO": 2.4, "RANKING": 4.0, "MARKET_INDICATOR": 8.0,
    "MARKET_INDICATOR_CHART": 4.0,
    "SECTOR": 4.0,  # 2026-12-09 실호출 x-ratelimit-limit 5 (가정 0.8보다 큼) × 0.8
}
# 여러 페이지 받는 차트·하루 1번 섹터 저장(수백 번)은 한 그룹 안에서 순서대로
SERIAL = ("MARKET_DATA_CHART", "MARKET_INDICATOR_CHART", "SECTOR")
# 매 초 시작 무렵(벽시계 소수 0.97~0.28)엔 보내지 않는다 (D130). 2026-12-09 실호출: 한도 헤더 remaining 9~14/15인데
# 429 rate-limit-exceeded가 초 소수 0.0~0.2에 보낸 요청에만 남(초당 1~3건이어도 0.08에 11/150, 0.4에 0/150)
EDGE = (0.97, 0.28)
TIMEOUT_S = 8.0
REFRESH_BEFORE_S = 600  # 만료 10분 전이면 재발급
TOKEN_ERRORS = ("invalid-token", "expired-token", "token-revoked")
BATCH = 200  # prices·stocks·지표 한 번에 최대
TRADES_MAX = 50  # /trades count 최대 (2026-12-09 실호출: 200이면 400 invalid-request, max 50)
SYMBOL_RE = re.compile(r"^[0-9A-Za-z.]{1,12}$")

INDEX_SYMBOL = {"KS11": "KOSPI", "KQ11": "KOSDAQ"}  # 우리 코드 → 토스 지표 심볼 (D88 코드 유지)
INDEX_CODE = {v: k for k, v in INDEX_SYMBOL.items()}


def base_url() -> str:
    url = config.value(KEY_BASE_URL) or HOST
    if url != HOST and not LOCAL_BASE.match(url):
        raise config.ConfigError(f"{KEY_BASE_URL}: {HOST} 또는 http://127.0.0.1:<포트>만")
    return url


def credentials() -> tuple[str, Secret] | None:
    """(client_id, secret). 둘 중 하나라도 비면 None → 연결 안 됨(외부 호출 0)."""
    cid = config.value(KEY_ID)
    secret = config.value(KEY_SECRET)
    return (cid, Secret(secret)) if cid and secret else None


def to_symbol(ref: Ref) -> str:
    """우리 코드 → 토스 심볼. 지수 표 밖이면 Unsupported(토스에 없음)."""
    if ref.scope == "kr_index":
        sym = INDEX_SYMBOL.get(ref.code)
        if sym is None:
            raise Unsupported(ref.code)
        return sym
    if ref.scope == "us":
        sym = ref.code.replace("-", ".")
    elif ref.scope == "kr":
        sym = ref.code
    else:
        raise Unsupported(ref.scope)
    if not SYMBOL_RE.match(sym):
        raise NotFound(ref.code)
    return sym


def to_code(scope: str, symbol: str) -> str:
    s = symbol.strip().upper()
    if scope == "kr_index":
        return INDEX_CODE.get(s, s)
    return s.replace(".", "-") if scope == "us" else s


def errors(status: int, body: Any) -> ProviderError:
    """토스 오류 → 중립 예외 (S11.arch 5절). 429·401·403·5xx는 http.py가 먼저 처리."""
    code = error_code(body)
    if status == 404:
        return NotFound(code or "not-found")
    if status == 400 and code in ("unsupported-market", "unsupported-symbol"):
        return Unsupported(code)
    return Unavailable(f"{status} {code or ''}".strip())


def make_http(client_id: str, secret: Secret, url: str, data_dir: Path = DATA_DIR,
              transport: Any = None, clock: Callable[[], float] | None = None,
              sleep: Callable[[float], None] | None = None,
              edge: tuple[float, float] | None = EDGE) -> ProviderHttp:
    kwargs: dict[str, Any] = {} if clock is None else {"clock": clock}
    auth = OAuth2ClientCredentials(TOKEN_PATH, client_id, secret, FileTokenStore(data_dir),
                                   refresh_before_s=REFRESH_BEFORE_S, revoked_codes=TOKEN_ERRORS, **kwargs)
    extra: dict[str, Any] = {} if sleep is None else {"sleep": sleep}
    return ProviderHttp(url, auth, ROUTES, RATES, errors, timeout_s=TIMEOUT_S, transport=transport, serial=SERIAL,
                        edge=edge, **extra)
