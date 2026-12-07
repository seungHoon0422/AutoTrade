# S7a·S7b 아키텍처 — 종목 검색, 종목 화면, 표시용 시세

결정 근거: `docs/DECISIONS.md` D67~D76 (D11·D19·D21·D26·D27·D34·D35·D39·D46 위에). 스키마 변경 없음(DB 테이블 추가 0). 여기 없는 것은 만들지 않는다.

## 0. 실제 호출 확인 (2026-12-08, `apps/api/.venv`, finance-datareader 0.9.202)

| 호출 | 행 | 시간 | 쓸 칸 | 메모 |
|---|---|---|---|---|
| `StockListing('KRX')` | 2,879 | 0.3초 | Code, Name, Market | Market: KOSDAQ 1,787 / KOSPI 935 / KONEX 107 / KOSDAQ GLOBAL 50. 코드 103개는 영숫자(`0126Z0`). 시가총액·가격 칸도 있으나 버림 |
| `StockListing('KRX-DESC')` | 2,879 | 0.2초 | — | 업종·대표자 등. 안 씀 |
| `StockListing('NASDAQ')` | 3,970 | 10.1초 | Symbol, Name | 네이버, 66쪽 순회. 중복 19. ETF 없음(QQQ 없음) |
| `StockListing('NYSE')` | 2,763 | 5.6초 | Symbol, Name | 클래스주가 `BRK B`(공백), 우선주 `TFIN PR` 등 480개 비표준 |
| `StockListing('S&P500')` | 503 | 0.5초 | — | `BRK-B`가 `BRKB`라 universe 형식과 다름. 안 씀 |
| `DataReader` 5년 일봉 | 1,227(005930) · 1,260(AAPL) | 0.1~0.4초 | Close | `0126Z0`·`247540`·`BF-B`·`IBM` 성공. `BRK.B`·없는 코드 → 404 |

- 미국 합계 6,733 → 정규화(공백·점 → `-`, `^[A-Z]{1,5}(-[A-Z])?$`, 중복 제거) 후 **6,300**. universe 미국 10개 전부 포함.
- 저장 크기(code, name, exchange만): kr ≈ 80KB, us ≈ 280KB.
- 미국 일봉은 요청 시작 하루 전 봉이 섞여 옴(야후 시간대). 날짜 자르기는 우리 쪽에서.

## 1. 모듈 경계

```
app/listing.py   종목 목록: FdrListing / FakeListing, 파일 캐시, 검색 함수     (D67·D68·D69)
app/prices.py    + QuoteSource (FdrQuotes / FakeQuotes), 표시용 캐시           (D71·D73)
                 기존 PriceSource·FdrPrices·_fdr_fetch·data/prices 는 한 줄도 안 바꿈
app/stocks.py    종목 화면 조립(목록 확인 → 시세 → 숫자 → 관계 줄), 읽기만     (D70·D75)
routes.py        GET /api/stocks/search, GET /api/stocks/{market}/{code}
```

경계 테스트(기존 `test_import_boundaries` 옆에 추가) — D72·D76
- `FinanceDataReader` 문자열은 `prices.py`·`listing.py`에만.
- `backtest`·`runs`·`proposer`·`proposals`·`versions`·`guardrails` 패키지는 `listing`·`stocks` import 0, `QuoteSource`·`FdrQuotes`·`quote_source` 글자 0.
- `stocks.py`·`listing.py`에 `INSERT`·`UPDATE`·`DELETE` 0.

## 2. 인터페이스 초안

```python
# ---- app/listing.py ----
Market = Literal["kr", "us"]
class Listed(TypedDict):
    market: Market; exchange: Literal["KOSPI", "KOSDAQ", "NASDAQ", "NYSE"]; code: str; name: str

class ListingUnavailable(Exception): ...          # 그 시장 파일이 아예 없음 → 503 listing_unavailable

class ListingSource(Protocol):
    name: str                                      # "fdr" | "fake"
    def rows(self, market: Market) -> list[Listed]: ...   # 네트워크를 기다리지 않음. 없으면 ListingUnavailable

class FdrListing:   # data/listings/fdr/{market}.json, 낡으면 배경 갱신 시작 후 낡은 것 반환 (D68)
    def __init__(self, cache_dir=DEFAULT_LISTING_DIR, fetch: Callable[[Market], list[Listed]] = _fdr_listing): ...
    def refresh_if_stale(self, market: Market) -> None: ...   # 앱 시작(lifespan)·rows()에서 호출, 시장별 동시 1개
class FakeListing:  # fixtures/fake_stocks.json "stocks"

def search(source: ListingSource, q: str, limit: int = 20) -> list[Listed]: ...   # D69
def find(source: ListingSource, market: Market, code: str) -> Listed | None: ...

# 파일 모양 (덮어쓰기 허용, tmp → os.replace, 행 수 하한 통과 때만)
# {"source": "fdr", "market": "us", "fetched_at": "2026-12-08T01:02:03Z", "rows": [["AAPL", "Apple Inc.", "NASDAQ"], ...]}

# ---- app/prices.py (추가) ----
class QuoteSource(Protocol):
    name: str
    def daily(self, market: str, code: str) -> list[Bar]: ...   # 마감된 날까지의 일봉 종가 ≈ 5년. 실패 PriceError

class FdrQuotes:    # data/quotes/fdr/{market}/{code}.json, 덮어쓰기 허용 (D71)
    def __init__(self, cache_dir=DEFAULT_QUOTE_DIR, fetch=_fdr_daily, now=lambda: datetime.now(timezone.utc)): ...
class FakeQuotes:   # fixtures/fake_stocks.json 의 quote 공식, 끝 날짜 고정 (D74)

def quote_source() -> QuoteSource: ...   # price_source()와 같이 AUTOTRADE_PRICES=fake 하나로 전환
```

## 3. API (D69·D70)

```
GET /api/stocks/search?q=삼성
  200 {"results": [{"market": "kr", "exchange": "KOSPI", "code": "005930", "name": "삼성전자"}, ...]}  최대 20
  q 공백뿐·없음 → 200 {"results": []}       q 40자 초과 → 422       목록 파일 없음 → 503 listing_unavailable

GET /api/stocks/{market}/{code}                         S7a
GET /api/stocks/{market}/{code}?range=1m|3m|1y|5y       S7b (없으면 1y. 다른 값 422)
  200 {"stock": null}                         코드 형식이 틀림 · 목록에 없음 (D11)
  200 {"stock": {
        "market": "kr", "exchange": "KOSPI", "code": "005930", "name": "삼성전자", "currency": "KRW",
        "last": {"date": "2026-12-07", "close": 185400},
        "prev": {"date": "2026-12-04", "close": 188800},
        "change": -3400, "change_pct": -1.8,
        // ---- S7b에서 키 추가 ----
        "chart": {"range": "1y", "points": [["2025-12-08", 101000], ...],
                  "first": {...}, "last": {...}, "high": {"date", "close"}, "low": {"date", "close"},
                  "change": 84400, "change_pct": 83.56},
        "relation": null | {"candidate": true, "universe_as_of": "2025-01-02",
                            "run": null | {"id": 12, "period": {"start", "end"},
                                           "trades": [{"t": 1, "date": "2025-01-02", "action": "buy"},
                                                      {"t": 6, "date": "2025-01-06", "action": "stop"}]}}
      }}
  503 listing_unavailable / 503 prices_unavailable (캐시도 없고 받기 실패)
```

- 화면 하나 = 읽기 API 하나(D19). 기간을 바꾸면 같은 API를 `range`만 바꿔 다시 부른다(캐시라 머리 값 계산은 공짜).
- `t` = 그 실행 `trades` 배열의 순번(D39). 링크 `/decisions?run={id}&t={t}`.
- 문구는 프론트. 서버는 사실(값, 날짜, 순번)만.

## 4. 캐시 두 개는 서로 모른다 (D71)

| | 백테스트 시세 (그대로) | 표시용 시세 (새로) |
|---|---|---|
| 클래스 | `FdrPrices` | `FdrQuotes` |
| 폴더 | `data/prices/fdr/{m}/{code}_{start}_{end}.json` | `data/quotes/fdr/{m}/{code}.json` |
| 쓰기 | write-once (D27) | 덮어쓰기 (tmp → os.replace) |
| 범위 | 가드레일 기간 | 오늘 − 5년 − 14일 ~ 오늘 |
| 신선 | 영원 | `fetched_at` ≥ 가장 최근 마감 기준 시각 |
| 쓰는 곳 | `runs` 계산 | `stocks.py` 화면만 |

마감 기준 시각: kr 매일 16:00 `Asia/Seoul`, us 매일 16:30 `America/New_York`(`zoneinfo`, tzdata 있음). 받은 봉 중 그 시장 현지 날짜가 오늘이고 기준 시각 전이면 버린다(장중 값이 "종가"로 보이지 않게). 주말·휴장일엔 하루 한 번 헛걸음 — 허용.

갱신 실패 + 낡은 파일 있음 → 낡은 파일 그대로 반환(날짜가 화면에 보이므로 사실). 같은 종목 실패 후 60초 동안은 다시 안 부름(메모리 dict).

`.gitignore`에 `apps/api/data/listings/`, `apps/api/data/quotes/` 두 줄.

## 5. 숫자 규칙 (D73)

- 저장할 때 반올림: kr 정수, us 소수 2자리(`Decimal` ROUND_HALF_UP). 이후 모든 값은 저장된 값에서 계산.
- `change` = last − prev, `change_pct` = change ÷ prev × 100, 소수 2자리.
- 기간 시작 = 마지막 봉 날짜에서 달력으로 1·3개월 / 1·5년 전(말일 넘치면 그 달 말일). 시작일 **이상** 봉 전부.
- 최고·최저 = 종가 기준, 같은 값이 여럿이면 **이른 날짜**. 기간 등락 = 첫 봉 → 마지막 봉.
- 점은 줄이지 않는다(5년 ≈ 1,260점, ≈ 30KB).

## 6. 가짜 모드 (D74)

`AUTOTRADE_PRICES=fake` 하나로 `price_source`·`quote_source`·`listing_source` 모두 가짜. 네트워크·캐시 파일 0. `fake_prices.json`(S3a 정답)은 안 건드림.

`apps/api/fixtures/fake_stocks.json`
```json
{
  "_note": "가짜 종목 목록과 표시용 시세 (D74). 실제 값 아님",
  "end": "2026-12-04",
  "stocks": [
    {"market": "kr", "exchange": "KOSPI",  "code": "005930", "name": "삼성전자",       "quote": {"base": 50000, "step": 500, "phase": 0}},
    {"market": "kr", "exchange": "KOSPI",  "code": "005935", "name": "삼성전자우",     "quote": {"base": 40000, "step": 400, "phase": 5}},
    {"market": "kr", "exchange": "KOSPI",  "code": "000660", "name": "SK하이닉스",     "quote": {"base": 90000, "step": 900, "phase": 10}},
    {"market": "kr", "exchange": "KOSPI",  "code": "035720", "name": "카카오",         "quote": {"base": 30000, "step": 300, "phase": 15}},
    {"market": "kr", "exchange": "KOSDAQ", "code": "247540", "name": "에코프로비엠",   "quote": {"base": 80000, "step": 800, "phase": 25}},
    {"market": "us", "exchange": "NASDAQ", "code": "AAPL",  "name": "Apple Inc.",              "quote": {"base": 150, "step": 1.25, "phase": 12}},
    {"market": "us", "exchange": "NASDAQ", "code": "NVDA",  "name": "NVIDIA Corporation",      "quote": {"base": 40,  "step": 0.5,  "phase": 20}},
    {"market": "us", "exchange": "NASDAQ", "code": "MSFT",  "name": "Microsoft Corporation",   "quote": {"base": 300, "step": 2.5,  "phase": 35}},
    {"market": "us", "exchange": "NYSE",   "code": "BRK-B", "name": "Berkshire Hathaway Inc.", "quote": {"base": 350, "step": 3,    "phase": 12}},
    {"market": "us", "exchange": "NYSE",   "code": "IBM",   "name": "International Business Machines", "quote": {"base": 140, "step": 1, "phase": 8}},
    {"market": "us", "exchange": "NYSE",   "code": "APLE",  "name": "Apple Hospitality REIT Inc"}
  ]
}
```
- 날짜 = `end`에서 거꾸로 평일(월~금) 1,320개, 휴일 없음. i = 0(가장 이른 날)부터.
- 종가 i = `base + step × |((i + phase) mod 40) − 20|`, kr 정수, us 소수 2자리. 실제 값이 아님이 공식으로 드러남.
- `quote` 없는 APLE → `PriceError` → 503 `prices_unavailable`(실패 화면 QA). "apple" 검색은 2건(순서 규칙 확인).
- phase는 개발이 테스트로 확인해 조정: **005930 마지막 날 상승, AAPL 마지막 날 하락**이 되게(상승·하락 색 QA). 조정한 값을 이 표에 반영.
  - 개발 조정(2026-12-08): AAPL phase 30 → **12**(30이면 마지막 날 +$1.25 상승). 005930은 0 그대로(+500 상승). `tests/test_stocks.py` `test_head_005930_up`·`test_head_aapl_down`이 확인.
- NVDA는 universe 미국 후보 + 가짜 실행에 손절 기록 → 관계 줄 QA. 카카오·IBM은 후보 아님 → 관계 줄 없음 QA.

## 7. 관계 줄 (S7b, D75)

```
relation(conn, user_id, market, code):
  hv = 사용자 최신 harness_versions          없음 → null
  m  = parse_strategy(hv.files["strategy.yaml"]).market    StrategyError → null
  m != market → null                         (에이전트가 다루는 시장이 아님)
  candidate = code ∈ guardrails.universe(m).symbols         RuntimeError → null (D21 읽기만)
  run = runs.latest(conn, user_id)            (kind='backtest'만, D53)
  trades = [(t, date, action) for t, tr in enumerate(run.trades) if tr.code == code]   run.market != market 이면 []
  candidate 거짓이고 trades 없음 → null
```
- 관계 줄 계산 실패(예외)는 `relation: null`로 삼키고 log만. 시세 화면을 막지 않는다(D56과 같은 이유: 부가 정보).
- 문구는 "에이전트"가 주어(“내 에이전트의 2025년 모의매매 종목 후보예요”). 종목을 평가하는 말은 없음(절대 규칙 6).

## 8. 입력 검증·부하 (D76)

- `market`: `Literal["kr","us"]` 아니면 422. `code`: kr `^[0-9A-Z]{6}$`, us `^[A-Z]{1,5}(-[A-Z])?$`. 틀리면 `200 {"stock": null}`.
- 순서: 형식 → **목록에 있음** → 그때만 파일 경로·외부 호출. 목록 밖 코드로는 네트워크도, 캐시 파일도 생기지 않음.
- `q`: `max_length=40`, NFKC + casefold + 공백·`.`·`-` 제거 후 메모리 비교만. 정규식·파일·외부 호출에 쓰지 않음.
- 외부 호출은 모듈 전역 `ThreadPoolExecutor` 안에서만: 시세 `max_workers=4`, `future.result(timeout=10)`; 목록 `max_workers=1`, 60초. 타임아웃은 `PriceError`/갱신 실패로 처리.
- 같은 종목 동시 요청 → 종목별 `threading.Lock`으로 한 번만 받고 나머지는 캐시를 읽음.
- 프론트 타임아웃: 검색 10초, 종목 15초.
