# S9a 아키텍처 — OHLCV, 기본 시세 표, 캔들 차트와 지표

결정 근거: `docs/DECISIONS.md` D79~D85, D89, D90 (D26·D27·D46·D67·D70~D76 위에). DB 스키마 변경 없음. 여기 없는 것은 만들지 않는다.

## 0. 실측 (2026-12-08, `apps/api/.venv`, finance-datareader 0.9.202, npm 레지스트리)

| 호출 | 열 | 메모 |
|---|---|---|
| `DataReader('005930')` | Open High Low Close Volume Change | 거래정지일은 시·고·저가 0일 수 있음 → 6절 보정 |
| `DataReader('AAPL')` | Open High Low Close Volume Adj Close | `Close` 사용(D26 그대로), `Adj Close` 안 씀 |
| `StockListing('KRX')` | … Stocks … | 상장주식수. PER·PBR 칸 없음 |
| `lightweight-charts` | 5.3.0 (2026-11-10), Apache-2.0 | 의존성 `fancy-canvas` 2.1.0. production.mjs 190KB, gzip 61KB. npm 패키지엔 NOTICE 파일 없음(저장소에만) |

## 1. 모듈 경계

```
app/prices.py   QuoteSource 반환을 종가 → 일봉 OHLCV(Candle)로. Instrument 추가. FdrPrices·_fdr_fetch·data/prices·Bar 그대로
app/chart.py    (새) 순수 함수: 봉 묶기, 기간 시작, 머리·52주·차트 통계·일별 표. IO 없음
app/stocks.py   종목 화면 조립: 형식 → 목록 → Instrument → 시세 → chart.py → 시가총액 → 관계 줄
app/listing.py  국내 행에 상장주식수 칸, shares_of(). Listed 4키 그대로
web/src/stocks/indicators.ts   (새) 지표 계산 한 곳. 순수 함수
web/src/stocks/CandleChart.tsx (새) lightweight-charts를 import하는 유일한 파일, lazy 로드
```

## 2. 저장 형식 (D79·D80)

| | 지금 (S7a) | S9a |
|---|---|---|
| 파일 | `data/quotes/fdr/{kr\|us}/{code}.json` | 같은 경로 (지수는 S9b `index/`) |
| 형식 표시 | 없음 | `"format": 2` |
| 봉 | `[날짜, 종가]` | `[날짜, 시, 고, 저, 종, 거래량\|null]` |
| 범위 | 오늘 − 5년 − 14일 | 오늘 − 5년 − **200일** (일봉 이동평균 120이 5년 기간 첫날부터 그려지게, 국내 ≈ 131거래일) |
| 옛 파일 | — | `format ≠ 2`는 **없는 것과 같음**: 다시 받아 덮어씀. 받기 실패면 503(종가만으론 화면을 못 채움). 미리 지우지 않음 |
| 백테스트 캐시 | `data/prices` write-once | **변경 없음**(D27·D72). `FdrPrices` 한 줄도 안 바꿈 |

## 3. 인터페이스·응답 초안

```python
# ---- app/prices.py (S9a) ----
Candle = tuple[str, int | float, int | float, int | float, int | float, int | None]  # 날짜, 시, 고, 저, 종, 거래량

class Instrument(NamedTuple):      # 표시용 시세 한 종목의 규칙. 만드는 곳: stocks.py(목록 확인 뒤), market.py(고정 표)
    folder: str                    # 캐시 하위 폴더 "kr" | "us" | "index"
    code: str                      # 우리 코드 = 파일 이름 = 주소. 예: "005930", "USDKRW"
    symbol: str                    # FDR에 넘기는 값. 보통 code, 환율만 "USD/KRW"
    close_rule: str                # 마감 기준 "kr" | "us" | "fx" (S9b)
    decimals: int                  # 국내 주식 0, 그 밖 2 (D80)

class QuoteSource(Protocol):
    name: str
    def daily(self, inst: Instrument) -> list[Candle]: ...   # 마감된 날까지, 오름차순. 실패 PriceError

# ---- app/listing.py ----
class ListingSource(Protocol):
    name: str
    def rows(self, market: Market) -> list[Listed]: ...            # Listed 4키 그대로 (code, name, exchange, market)
    def shares_of(self, market: Market, code: str) -> int | None: ...   # 국내만. 미국·없음·0 이하 → None
# 파일: {"format": 2, "source", "market", "fetched_at", "rows": [[code, name, exchange, shares|null], ...]}
# format ≠ 2 → 행은 그대로 쓰고(shares None) 낡은 것으로 보고 배경 갱신 (D68 그대로)

# ---- app/chart.py (순수) ----
Interval = Literal["d", "w", "m"]
Range = Literal["1m", "3m", "6m", "1y", "3y", "5y"]
RANGE_MONTHS = {"1m": 1, "3m": 3, "6m": 6, "1y": 12, "3y": 36, "5y": 60}
ALLOWED = {"d": set(RANGE_MONTHS), "w": {"3m", "6m", "1y", "3y", "5y"}, "m": {"1y", "3y", "5y"}}  # 밖이면 422
def group(daily: list[Candle], interval: Interval) -> list[Candle]: ...
def view(inst: Instrument, daily: list[Candle], rng: Range, interval: Interval) -> dict: ...  # 아래 응답의 공통 부분
```

```
GET /api/stocks/{market}/{code}?range=1y&interval=d      range 6개(기본 1y), interval d|w|m(기본 d), 조합 밖 422
200 {"stock": {
  "market": "kr", "exchange": "KOSPI", "code": "005930", "name": "삼성전자", "currency": "KRW", "decimals": 0,
  "last":  {"date": "2026-12-04", "open": 59000, "high": 60000, "low": 58500, "close": 59500, "volume": 3000000},
  "prev":  {"date": "2026-12-03", "close": 59000} | null,
  "change": 500, "change_pct": 0.85,
  "w52":   {"high": {"date", "price"}, "low": {"date", "price"}},     // 일봉 고가·저가, 마지막 봉 − 1년 이상
  "shares": 5000000000 | null, "market_cap": 297500000000000 | null,  // 국내만. shares × last.close. 미국은 둘 다 null
  "chart": {
    "range": "1y", "interval": "d",
    "bars":  [["2021-05-18", o, h, l, c, v|null], ...],   // 그 봉 단위 전부(캐시 첫날부터). 지표 여유 봉 겸용
    "from":  1059,                                        // 기간 첫 봉 순번. 화면은 bars[from:]만 보임
    "first": {"date", "close"}, "last": {"date", "close"},
    "high":  {"date", "price"}, "low": {"date", "price"}, // 기간 안 일봉 고가·저가
    "change", "change_pct"                                 // 기간 첫 일봉 종가 → 마지막
  },
  "days": [{"date", "open", "high", "low", "close", "volume", "change", "change_pct"}, ...],  // 최근 20거래일, 최신 먼저
  "relation": ...                                          // S7b 그대로
}}
```

## 4. 계산 위치 (D81·D82·D83)

| 무엇 | 어디 | 이유 |
|---|---|---|
| 반올림, 머리, 52주, 기간 통계, 일별 표 | 서버 `chart.py` | D73: 숫자 규칙 한 곳, pytest로 대조 |
| 주·월봉 묶기 | 서버 `chart.py` | 봉 단위는 주소 상태(D70 "같은 API, 인자만"). 묶기 규칙을 pytest로 고정 |
| 이동평균·볼린저·RSI·MACD | 프론트 `indicators.ts` 한 파일 | 켜고 끄기는 화면 상태(주소 X). 서버가 11개 선을 늘 보내면 응답만 커짐. O(n) |
| 캔들/선, 십자선 값 | 프론트 | 받은 봉 값 그대로 보여 줄 뿐 |

- 여유 봉: `bars`를 **캐시 첫날부터 전부** 보낸다(일봉 ≈ 1,400개, ≈ 60KB). 지표를 항상 같은 첫 봉에서 계산하므로 **기간을 바꿔도 같은 날 지표 값이 같다**(Wilder·EMA는 시작점에 따라 값이 달라짐). 일봉 이동평균 120은 5년 기간 첫날부터 그려짐. 주·월봉에서 앞 데이터가 모자란 선은 모자란 구간만 안 그림(주봉 120은 5년 중 뒤쪽 ≈ 2.7년만).
- 기간 통계·52주는 봉 단위와 무관하게 **일봉**에서 계산 → 봉을 바꿔도 숫자가 안 바뀜.

## 5. 숫자 규칙 (D80·D81, D73 보완)

| 항목 | 규칙 |
|---|---|
| 반올림 | 저장 때 한 번, `Decimal` ROUND_HALF_UP. **자릿수는 종목 종류**: 국내 주식 0, 미국 주식·지수·환율 2. 거래량 정수 |
| 시·고·저 보정 | 값이 없거나 0 이하 → 종가로 채움. 그다음 고가 = max(시,고,저,종), 저가 = min(…) |
| 거래량 없음 | 열이 없거나 전 기간 0 → 전부 `null`(화면에서 막대·칸 숨김). 하루 NaN → 그날 `null` |
| 주·월봉 | 주 = ISO 주(월~일), 월 = 달력 월. 시 = 첫날 시가, 고 = 최대, 저 = 최소, 종 = 끝날 종가, 거래량 = 합(전부 null이면 null). **날짜 = 묶음의 첫 거래일**. 마지막 묶음은 진행 중이어도 그대로 |
| 기간 시작 | D73 그대로(마지막 일봉 날짜에서 달력 N개월 전, 말일 보정). `from` = 날짜 ≥ 시작인 첫 봉 |
| 최고·최저 | **고가·저가 기준**(차트 기간, 52주 모두. D73의 종가 기준을 바꿈). 같은 값이면 이른 날짜. 응답 키 `price` |
| 52주 | 마지막 일봉 날짜 − 12개월(위 기간 규칙) 이상 일봉 |
| 시가총액 | 국내만, `shares × last.close` 정수. 날짜는 따로 안 둠(머리의 마지막 날 종가 기준) |
| 일별 표 | 최근 20개 일봉, 최신 먼저. 전날 대비 = 그날 종가 − 직전 일봉 종가(21번째 봉 사용, 없으면 null) |

## 6. 지표 공식 (D83, `indicators.ts`)

입력 = `chart.bars`의 종가 배열(봉 단위 그대로). 모자란 앞부분은 `null`(안 그림).

| 지표 | 공식 | 첫 값 순번 |
|---|---|---|
| 이동평균 5·20·60·120 | 종가 n개 단순평균 | n−1 |
| 볼린저 | 중심 = 이동평균 20, 위·아래 = 중심 ± 2 × 모표준편차(÷20) | 19 |
| RSI 14 | 변화 d = cᵢ − cᵢ₋₁. 첫 평균 상승·하락 = 처음 14개 변화의 단순평균, 이후 Wilder `a = (a×13 + x)/14`. RSI = 100 × G/(G+L), G+L = 0이면 50 | 14 |
| MACD 12·26·9 | EMA_k: α = 2/(k+1), 첫 값 = 처음 k개 단순평균. MACD = EMA12 − EMA26, 시그널 = MACD의 EMA9(같은 시작 방식), 막대 = MACD − 시그널 | 25 / 33 |

- 계산은 JS number, **표시할 때만** 반올림: 가격 단위(이동평균·볼린저·MACD)는 `decimals`, RSI는 2자리. 0에서 먼 쪽 half-up(부호 대칭).
- 테스트 `indicators.test.mjs`(node --test, `compare.test.mjs`와 같은 방식): 손으로 계산한 짧은 배열 + 가짜 005930 마지막 값.
- 해석 말·신호 표시 없음. RSI 70·30은 선만(D89).

## 7. 차트 라이브러리 (D85)

| 항목 | 결정 |
|---|---|
| 도입 | `lightweight-charts` **5.3.0 고정**(기존처럼 정확한 버전). 캔들·거래량·선·여러 칸(v5 pane)으로 RSI·MACD 한 차트 안에 |
| 위치 | `stocks/CandleChart.tsx`만 import. `React.lazy`로 종목·지수 화면에서만 로드(홈 번들에 안 들어감) |
| 라이선스 표기 | `layout.attributionLogo: true`(v5 기본값, 끄지 않음, CSS로 가리지 않음) = tradingview.com 링크 포함. 차트 아래 NOTICE 글 줄은 두지 않음(문구 규칙, 사용자 결정 2026-12-08) |
| 375 폭 | `autoSize: true`, 세로 터치 끌기는 페이지 스크롤에 양보(`handleScroll.vertTouchDrag: false`). 색은 CSS 토큰을 `getComputedStyle`로 읽어 넘김(canvas는 CSS 변수 못 씀) |
| 날짜 | `'YYYY-MM-DD'` 문자열 그대로(시간대 변환 없음) |
| `LineChart` | **그대로 둠**. 홈 자산 그래프(D77)와 S9b 시장 칸 작은 추이가 계속 씀. S7b `StockChart`의 선 차트 자리만 `CandleChart`로 교체(선 모드도 lightweight-charts) |

## 8. 상장주식수와 순위 우회 방지 (D84, D67 보완)

- 목록 파일 국내 행에 4번째 칸 `shares`. 미국은 `null`. `Listed`(검색·찾기 결과)는 **4키 그대로** — 상장주식수는 `shares_of()`로만 나온다.
- 상장주식수·시가총액이 응답에 나오는 곳은 `GET /api/stocks/{market}/{code}` 하나(한 종목). 여러 종목을 이 값과 함께 돌려주는 API 없음.

테스트 (`tests/test_stocks.py`)
1. `search()` 결과가 상장주식수를 뒤섞은(역순·0·None) 목록에서도 **완전히 같다**.
2. 검색 응답 행 키 = `{market, exchange, code, name}` 정확히.
3. `shares` 글자는 `listing.py`·`stocks.py`에만(app 전체 grep). `listing.py`에서 `shares`가 `sort`·`sorted`·`min`·`max`·`heapq.*` 호출 안에 없음(AST).
4. `/api/market`(S9b) 응답에 `shares`·`market_cap` 키 없음.

## 9. 가짜 모드 (D88 중 S9a 몫)

`fake_stocks.json` `quote`에 `volume` 추가, 국내 4종목에 `shares` 추가. 종가 공식·`end`·`phase` 그대로(S7a 상승·하락 색 유지). `fake_prices.json` 안 건드림.

| 값 | 공식 (i = 0이 가장 이른 날) |
|---|---|
| 종가 cᵢ | `base + step × \|((i+phase) mod 40) − 20\|` (그대로) |
| 시가 | `cᵢ₋₁`, i = 0이면 c₀ |
| 고가·저가 | `max(시,종) + step`, `min(시,종) − step` (반올림 불필요) |
| 거래량 | `volume × (1 + ((i+phase) mod 5))`. `volume` 없으면 null |
| 상장주식수 | 005930 5,000,000,000 / 005935 800,000,000 / 000660 700,000,000 / 035720 400,000,000 / **247540 없음**(시가총액 숨김 QA) |
| 거래량 기준 | 국내 1,000,000, 미국 10,000,000 (개발이 종목별 같게 넣음) |

## 10. 경계 테스트 (D90)

- 판단 코드(`backtest`·`runs`·`proposer`·`proposals`·`versions`·`guardrails/*`)는 표시 모듈 `listing`·`stocks`·`chart`·`market` import 0, 글자 `QuoteSource`·`FdrQuotes`·`FakeQuotes`·`quote_source`·`Instrument`·`Candle` 0.
- **새 모듈 자동 포함**: `app/` 아래 파일이 위 글자나 표시 모듈을 쓰면 `DISPLAY = {listing, stocks, chart, market}` ∪ `{prices, routes}` 안에 있어야 함 → 새 파일은 분류 전까지 테스트 실패.
- `FinanceDataReader`는 `prices.py`·`listing.py`에만. `Instrument(` 생성은 `stocks.py`·`market.py`·`prices.py`에만(D76: 목록·고정 표를 거친 코드만 외부 호출).
- 표시 모듈에 `INSERT`·`UPDATE`·`DELETE` 0. `data/prices` 파일 수·내용이 S9a 테스트 전후 같음.
- 프론트: `lightweight-charts` import는 `CandleChart.tsx`에만(QA grep).
