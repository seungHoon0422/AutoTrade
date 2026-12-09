# L1d 아키텍처 — 백테스트 엔진 v2

근거: AGENTS 절대 규칙, `L1.analysis.md` 4·5·8·9·10·12절과 화면 1~4절, D8·D27·D28·D29·D30·D34·D36·D39·D53·D86·D135·D136, `guardrails/` 4파일(읽기만), `app/backtest.py`(v1), `app/runs.py`, `app/proposals.py`, `app/guardrails/`(L1b), `app/prices.py`(L1c, 미커밋).
결정 행: D137~D146 (`docs/DECISIONS.md`). `guardrails/`는 고치지 않는다. 바꿔야 할 값 1개는 사용자 질문(13절)으로 따로 둔다.

## 0. 경계 (무엇을 받아서 무엇을 내나)

| 쪽 | 쓰는 것 | 비고 |
|---|---|---|
| 가드레일(L1b) | `guardrails.conditions(market, None, engine_version=2, price_source=source.name)` → window·capital·as_of·fill·quantity·fx_source·costs_table·costs_hash·conditions_key | 구간은 계속 마지막(2025) 하나 (D136). 여러 구간은 L1e |
| 시세(L1c) | 시가·종가 조회 `source.bars(market, codes, start, end)` → `{code: [(날짜, 시가\|None, 종가)]}` | 시가 None = 그날 시초 체결 없음(거래정지) |
| 환율(L1c) | 환율 조회 `source.fx(...)` → `[(날짜, 환율)]` | 인자를 pair → 시리즈 id로 바꾼다 (4절, D140) |
| 엔진 | `backtest.run()` v2. guardrails·prices import 없음 (D29 유지) | 비용 표는 **inputs에 남는 사본**을 받아 엔진이 행을 고른다 → 기록만으로 재실행 가능 |
| 평가기 | `evaluate.summary(equity, capital_krw, trades)` | 엔진 출력 숫자만 (D29) |

## 1. 체결 (D137)

판단은 그날 종가, 체결은 다음 거래일 시가. 하루 처리 순서는 아래 하나로 고정한다.

```
달력 = 모든 종목에 종가가 있는 날 (v1과 같음). 2일 미만이면 NoTradingDays
D0(달력 첫날 = as_of): 판단만. 종목마다 매수 주문을 남긴다. 그날 자산 = 기준 금액(전부 현금)
Di (i ≥ 1):
  ① 시가 체결: 남은 주문(매수 → 손절 순, 종목은 후보 순)을 그날 시가로 체결. 시가 None이면 주문을 그대로 남긴다
  ② 종가 판단: 들고 있고 손절 주문이 없는 종목만. 종가 × 100 ≤ 체결가 × (100 − S) → 손절 주문 (signal_date = Di)
  ③ 종가 평가: 일별 자산 (5절)
```

| 경우 | 처리 |
|---|---|
| 첫 매수 | D0 종가 판단 → D1 시가. as_of 순위가 D0 **종가** 시가총액이라 D0 시가 매수는 미래 정보 |
| 손절 판단 시작 | 체결한 날(D1) 종가부터. 기준값 = 체결가(시가), 시장 통화(미국은 달러, 환율 무관) |
| 시가 None (거래정지, 예: 카카오 2021-04-12~14) | 주문은 남고, 시가가 있는 첫날 체결. 그 사이 종가 판단·평가는 평소대로 |
| 손절 주문이 마지막 날까지 체결 안 됨 (마지막 날 판단, 또는 시가 None이 끝까지) | 매도 없음. `end` 행에 `reason.pending = {action: "stop", signal_date, signal_close}` |
| 매수 주문이 마지막 날까지 체결 안 됨 | `skip` 행(`reason.why = "no_open"`, date = 마지막 날). 예산은 현금 |
| 시가 ≤ 0 | 엔진은 None 또는 양수만 받는다. 아니면 ValueError (L1c가 0을 None으로 바꿈) |
| runs 검사 | `equity[0][0] != universe_as_of`면 PriceError (첫 거래일 ≠ 종목 기준일, 조용히 밀리지 않게) |

## 2. 정수 주 (D138)

- 종목 예산 `B = capital_krw × P / 100` (Decimal 그대로, 반올림 없음). 현금이 남아도 예산은 늘지 않는다.
- 주 수 `n` = `buy_amount(n) ≤ B`인 **가장 큰 정수**. `buy_amount` = 3절 매수 총액(비용 포함).
  구현: `n = floor(B / (시가 × 환율)) + 1`에서 시작해 `buy_amount(n) > B`인 동안 1씩 줄인다 (올림 비용 때문에 공식 하나로 못 정함).
- `n = 0` → `skip` 행(`reason.why = "budget"`, `amount_krw: 0`), 예산은 현금. 예: 안정·입문 5% = 50만 원 < LG화학 2021 한 주.
- 남는 돈은 원화 현금, 이자 0. 판 대금으로 다시 사지 않는다(v1과 같음).

## 3. 비용 (D139)

한 거래 = 종목 하나, 방향 하나. 기호: `n` 주, `p` 체결가(시장 통화), `r` 환율(국내 1), `N = n × p`, `G = N × r` (모두 Decimal 정밀값).

| 항목 | 국내 | 미국 | 방향 |
|---|---|---|---|
| `commission` | `⌈G × commission_bps.buy\|sell / 10⁴⌉` | 같음 | 매수·매도 |
| `tax` | `⌈G × sell_tax_bps.KOSPI / 10⁴⌉` | — | 매도 |
| `sec_fee` | — | `⌈N × sec_fee_per_million_usd.rate / 10⁶ × r⌉` | 매도 |
| `taf` | — | `⌈min(n × taf.rate, taf.cap) × r⌉` | 매도 |
| `fx` | — | `⌈G × fx_spread_bps.value / 10⁴⌉` | 매수·매도 |

- `⌈ ⌉` = **원 단위 올림, 항목마다 한 번**. 센트 반올림 같은 중간 반올림 없음 (비용을 낮춰 잡지 않기, D136).
- `gross_krw = G`를 원 단위 반올림(ROUND_HALF_UP). 매수 `amount_krw = gross_krw + total`, 매도 `amount_krw = gross_krw − total`. 전부 정수라 원 오차 0.
- 행 고르기: 표마다 `from ≤ 체결일` 중 마지막 행(`end`는 마지막 날). 엔진이 inputs의 `costs.table` 사본에서 고른다. guardrails `cost_rows()`와 같은 결과인지는 테스트가 지킨다(11절 #12).
- 국내 거래세 열은 `KOSPI` 고정(엔진 상수, universe.yaml `rules.kr` = KOSPI 보통주). KOSDAQ 후보가 생기면 그때 종목별로.
- 환전 비용은 매매 금액 G 기준. 수수료분 환전은 무시(0.1% × 0.05% 수준).
- 슬리피지 없음 (D136). 키 자체를 만들지 않는다.
- `costs_krw` 키는 시장별 고정: 국내 `{commission, tax, total}`, 미국 `{commission, sec_fee, taf, fx, total}`. 해당 없는 방향은 0 (예: 매수 tax = 0). `skip` 행은 전부 0, `gross_krw` 0.

## 4. 원화 환산 (D140)

| 정할 것 | 결정 |
|---|---|
| 출처 | 추천 **FRED DEXKOUS (뉴욕 정오 매입률, FDR로 받음)** — L1c 질문 1의 (b). 야후 USD/KRW는 영국 서머타임 동안 날짜가 하루 밀려(런던 자정 봉) 날짜 규칙이 성립하지 않음. FRED는 뉴욕 영업일 날짜라 어긋남 없음. 바꾸려면 가드레일 값 변경 = 사용자 승인 (13절) |
| 날짜 규칙 | 미국 거래일 d의 체결·평가 환율 = 환율 봉 중 **날짜 < d**인 마지막 값. d 당일 정오 값은 d 시가(09:30 ET)보다 늦어 미래 정보 |
| 오래된 값 | 고른 봉이 d보다 7일 넘게 이르면 `NoFxRate` → runs가 PriceError |
| 받는 범위 | `fx(series, window.start − 14일, window.end)` (첫 체결 전 값 확보) |
| 현금 | 원화 하나. 매수 때 필요한 만큼 원→달러, 매도 대금은 즉시 달러→원. 달러 현금 잔고 없음 |
| 손절 판단 | 달러 가격으로 (1절). 환율은 금액에만 |
| 국내 | 환율 없음. trades `fx_rate: null`, inputs `fx: null` (0 아님) |
| 화면 시세 | 홈 시장 줄 USD/KRW(D86, 야후)는 그대로. 표시용과 백테스트용은 따로 (D72·D113) |

시리즈를 고르는 값은 가드레일에 둔다(AI가 유리한 환율을 고르지 못하게, conditions_key에도 들어감). 지금 `costs.yaml fx.source: fdr` = 야후 시리즈.

- `prices.py`에 표 하나 (D76 방식, 외부 호출 대상 고정). 키 = 가드레일 `fx.source` 값:
  `FX_SERIES = {"fdr": FDR "USD/KRW"(야후, L1c 그대로), "fred_dexkous": FDR "FRED:DEXKOUS"}`.
- `source.fx(series_id, start, end)`: 표에 없는 id → PriceError. 캐시 경로·키에 시리즈 포함 — 야후는 L1c 경로 `fdr/fx/USD-KRW_…` 그대로, FRED는 `fdr/fx/FRED-DEXKOUS_…` (안 섞임). `FakePrices.fx`는 표에 있는 id면 `fake_fx.json`의 USD/KRW를 준다.
- runs: 미국이면 `source.fx(c["fx_source"], …)`, `inputs.fx.series = c["fx_source"]`. 날짜 규칙(< d)은 두 시리즈 같음.
- **승인 전**(`fx.source: fdr`): 야후로 돈다(서머타임 동안 환율 날짜가 하루 어긋난 채, 알려진 한계). 승인 커밋 = 값 한 줄 변경 → conditions_key가 바뀌어 옛 미국 v2 실행과 자동으로 "조건 다름". 코드 변경 없음.
- 승인이 거절되면 대안 (a): 야후 봉 날짜를 런던 날짜로 고치는 처리를 L1c fetch에 넣는다(캐시 형식이 바뀌므로 경로에 `london` 표시).
- FDR의 FRED 열 이름(`DEXKOUS`)·빈 값(미국 공휴일 NaN) 처리는 개발이 실측 확인. NaN 날은 뺀다.

## 5. 일별 자산과 기간 끝 (D141)

- 일별 자산 = 그날 다 팔고 원화로 바꾸면 남는 돈: `현금 + Σ 보유 종목 sell_amount(n, 그날 종가, 그날 r, 그날 행)`. 각 항이 정수라 합도 정수, 따로 반올림 안 함.
- 손절 주문이 걸려 있지만 아직 안 판 종목도 보유로 평가.
- D0 자산 = 기준 금액.
- 마지막 날 보유 종목마다 `end` 행: `price` = 마지막 종가, 매도와 같은 식, `virtual: true`. 현금 변화 없음(v1과 같음).
- 검산: `equity[-1] = 마지막 현금 + Σ end.amount_krw` (원 오차 0).

## 6. 저장 키 (D142·D143) — 인터페이스 초안

```python
# app/backtest.py (순수 함수, guardrails·prices import 없음)
ENGINE_VERSION = 2
FILL = "next_open"; QUANTITY = "whole_shares"   # runs가 conditions()의 fill·quantity와 같은지 확인, 다르면 RuntimeError
KR_TAX_COLUMN = "KOSPI"
FX_MAX_AGE_DAYS = 7
DayBar = tuple[str, float | None, float]          # prices.DayBar와 같은 모양 (import 안 함)
FxBar = tuple[str, float]
class NoTradingDays(Exception): ...               # 달력 2일 미만 → runs가 PriceError
class NoFxRate(Exception): ...                    # 4절 → runs가 PriceError
def fx_on(fx: list[FxBar], day: str) -> tuple[str, Decimal]: ...   # 날짜 < day 마지막 봉. runs도 이걸로 first·last를 구함
def run(strategy, bars: dict[str, list[DayBar]], codes: list[str], capital_krw: int,
        costs: dict[str, list[dict]], fx: list[FxBar] | None) -> dict: ...  # {"trades", "equity"}; kr이면 fx None, us면 필수

# trades[i] (v1 키 유지 + 추가). 순번 = 배열 인덱스 (D39)
{"date": "체결일 | end: 마지막 날 | skip: 체결 시도일",
 "code": str, "action": "buy" | "stop" | "end" | "skip",
 "price": float,            # 체결가 = 시가 (end: 마지막 종가, skip: 시도일 시가 또는 null). 시장 통화
 "shares": int,             # 정수 주 (v1은 원화 기준 소수)
 "amount_krw": int,         # buy 낸 돈(비용 포함) / stop 받은 돈(비용 뺌) / end 청산 가치 / skip 0
 "gross_krw": int,          # 비용 전 금액
 "costs_krw": {"commission": int, "tax": int, "total": int}                                    # 국내
            | {"commission": int, "sec_fee": int, "taf": int, "fx": int, "total": int},         # 미국
 "fx_rate": float | None,   # 쓴 환율, 국내 null
 "virtual": bool,           # end만 true
 "signal_date": str | None, # buy·skip = D0, stop = 판단일, end = null
 "reason": {
   # buy·skip: {"entry", "position_size_pct", "budget_krw": int(내림)} + skip은 "why": "budget" | "no_open"
   # stop: {"entry_price", "stop_loss_pct", "threshold", "signal_close"}   (entry_price = 체결가)
   # end: {} 또는 {"pending": {"action": "stop", "signal_date", "signal_close"}}
 }}

# runs.inputs (v2). v1 키는 이름·뜻 그대로 둔다 (to_run·SAME_CONDITIONS가 읽음)
{"engine_version": 2,
 "period": {"start", "end"},                 # = window 날짜 (유지)
 "window": {"id", "start", "end"},
 "capital_krw", "market", "universe_as_of", "strategy", "symbols",   # 유지
 "fill": "next_open", "quantity": "whole_shares",
 "prices": {"source": "fdr" | "fake", "fields": ["open", "close"], "hash": "sha256:..."},  # hash = runs.prices_hash(bars)
 "fx": None | {"source": "fdr" | "fake", "series": "fdr" | "fred_dexkous", "hash": "sha256:...",    # hash = prices.fingerprint(받은 봉)
               "rule": "last_before_day", "first": ["날짜", 환율], "last": ["날짜", 환율]},  # first = fx_on(D1), last = fx_on(마지막 날)
 "costs": {"table": {...conditions()["costs_table"]}, "hash": conditions()["costs_hash"]},
 "conditions_key": "sha256:..."}

# runs.summary (평가기, EVALUATOR_VERSION = 2)
{"final_krw", "pnl_krw", "pnl_pct",          # 뜻 같음, 값은 비용 뺀 청산 가치 기준
 "evaluator_version": 2,
 "gross_final_krw": int,                     # = final_krw + costs_krw.total (같은 매매 기준, 비용 없이 다시 돌린 값 아님)
 "costs_krw": {...시장별 키, "total"}}        # 모든 trades(buy·stop·end·skip)의 costs_krw 합. end 가상 비용 포함
```

- `runs.prices_hash`는 `[list(b) for b in bars]`로 넓힌다. 2칸 Bar는 지금과 같은 JSON이라 v1 지문이 안 바뀐다.
- 평가기 버전은 **2로 올린다**: 출력 키가 늘고 trades를 입력으로 받는다. v1 실행은 다시 평가하지 않으므로 v2 평가기는 `costs_krw` 없는 trades를 받으면 KeyError(버그)로 둔다.
- `trades`·`equity` 칸 모양(`[[날짜, 원]]`)은 그대로 → 홈 그래프(S8)·판단 기록(S4) 경로 변경 없음.

## 7. 엔진 버전과 옛 실행 (D144)

| 곳 | L1d에서 |
|---|---|
| `backtest.run()` | v2로 **바꾼다**. v1 본문은 남기지 않는다 — v1 재계산은 커밋 `b84911d`(엔진 v1 마지막)로. v1 실행은 다시 계산할 일이 없고(조건 키가 달라 비교 불가) 읽기만 한다 |
| 옛 `runs` 행 | 손대지 않음(D8·D28). `to_run()`이 읽는 키(`period`, `prices.source`, `strategy`, `symbols`, `summary.final/pnl/pnl_pct`, trades `action`·`code`·`date`)는 v2에도 같은 이름 |
| Run 응답 | `engine_version` 추가(= `inputs.engine_version`). 화면이 문구를 고르는 유일한 기준 |
| `proposals.maybe_propose` | `inputs.engine_version < 2`면 바로 None. v2는 `source.bars()` + `prices_hash` 대조, 마지막 종가 = 마지막 날 봉 종가. 생성기 규칙(`reason.entry_price` < 마지막 종가)은 그대로 |
| 검증 실행 (D53) | `SAME_CONDITIONS` 5개 그대로 + **근거 inputs에 `conditions_key`가 있으면 같아야 함**(비용 표·체결 규칙이 바뀐 뒤 같은 조건인 척 못 하게). v1 근거 → engine_version이 달라 409 `conditions_changed`(의도대로) |
| `stocks.py` 마커, 홈 판단 목록 | `action`·`date`만 읽음 → 변경 없음 |
| 화면 (최소) | v2 실행에 "그날 종가로 샀어요/팔았어요", "수수료(와 환율)는 빼고 계산했어요"가 **나오면 안 됨**. `engine_version ≥ 2`면 다른 문구(디자이너가 정함, 짧게). 판단 기록의 손절 "종가" 칸 = `reason.signal_close ?? price`. 그 밖의 표시는 L1e |
| `api.ts` | Trade에 v2 키를 선택 필드로, `shares`·`amount_krw` 주석 갱신, Run에 `engine_version` |

## 8. 시세 캐시 (D145·D146)

- L1c 형식을 D27의 확장으로 확정: `fdr/bars/{market}/…`·`fdr/fx/{시리즈}_…`, `"format": 2` + 내용 지문, 읽을 때 지문·키가 다르면 `CacheMismatch` 거부, 덮어쓰지 않음, 고침은 사람이 파일 삭제. 옛 `fdr/{market}/…`(종가만)은 v1용으로 그대로.
- `CacheMismatch`는 L1d에서 PriceError와 같이 503 `prices_unavailable`. 따로 알리는 화면·detail은 L1e.

## 9. 가짜 모드 (`AUTOTRADE_PRICES=fake`)

- L1c `FakePrices.bars()`(시가 = 전날 종가, 첫날은 그날 종가 → 갭 없음) + `fake_fx.json` USD/KRW 5일 그대로 쓴다. 픽스처 값 변경 없음.
- conditions_key의 `fx_source`는 가드레일 값, 실제 출처는 `inputs.fx.source = "fake"`. `price_source = "fake"`가 키에 있어 실제 실행과 키가 안 섞임.
- 가짜 모드는 `fx.source` 값과 상관없이 `fake_fx.json`을 쓴다 → 승인 전후 정답 같음.

## 10. 정답 표 (손 계산, 엔진과 독립 계산으로 확인)

공통: 날짜 D0~D4 = 2025-01-02, 01-03, 01-06, 01-07, 01-08. 종가 A [100,95,91,110,120], B [50,48,45,40,60], C [200,210,190,185,182] (S3a 표). 기준 1,000만 원, 3종목 × 30%. 비용 = `costs.yaml` 2025-01 행(국내 수수료 1.5bp·거래세 15bp / 미국 수수료 10bp·SEC 27.80·TAF 0.000166 상한 8.30·환전 5bp). 환율 = `fake_fx.json` [1400,1410,1390,1420,1430] → D1~D4가 쓰는 값 1400, 1410, 1390, 1420 (01-08의 1430은 안 쓰임).

**단위 테스트 픽스처** (`test_backtest.py`, 시가에 갭 하나): 시가 A [100,100,95,91,110], B [50,50,48,**44**,40], C [200,200,210,190,185]

| 경우 | 일별 자산 D0~D4 | 비용 합계 | 비용 전 |
|---|---|---|---|
| 국내 S=10 | 10,000,000 / 9,864,010 / 9,265,107 / 9,699,319 / **9,953,857** | 수수료 2,696 · 거래세 13,455 · 합 16,151 | 9,970,008 |
| 국내 S=8 | … / 9,130,354 / **9,085,437** | 2,566 · 12,150 · 14,716 | 9,100,153 |
| 미국 S=10 | 10,000,000 / 9,849,288 / 9,333,087 / 9,645,319 / **10,025,137** | 수수료 17,413 · SEC 244 · TAF 18 · 환전 8,708 · 합 26,383 | 10,051,520 |

국내 S=10 매매 (주·금액·비용 합):

| # | 날짜 | 종목 | 행동 | 가격 | 주 | amount_krw | 비용 |
|---|---|---|---|---|---|---|---|
| 0 | 01-03 | A | buy | 100 | 29,995 | 2,999,950 | 450 |
| 1 | 01-03 | B | buy | 50 | 59,991 | 3,000,000 (예산 딱 맞음) | 450 |
| 2 | 01-03 | C | buy | 200 | 14,997 | 2,999,850 | 450 |
| 3 | 01-07 | B | stop (판단 01-06 종가 45, 갭 시가 44) | 44 | 59,991 | 2,635,248 | 수수료 396 · 세 3,960 |
| 4 | 01-08 | A | end (virtual) | 120 | 29,995 | 3,593,460 | 540 · 5,400 |
| 5 | 01-08 | C | end (virtual) | 182 | 14,997 | 2,724,949 | 410 · 4,095 |

마지막 현금 3,635,448 + 3,593,460 + 2,724,949 = 9,953,857 (검산).
국내 S=8: A도 01-06 종가 91 ≤ 92로 판단 → 01-07 시가 91 매도(2,725,040). C는 01-08 종가 182 ≤ 184로 **마지막 날 판단 → 미체결**, `end.reason.pending = {stop, 2025-01-08, 182}`.
미국 S=10 매수: A 21주 2,944,410 / B 42주 2,944,410 / C 10주 2,804,200 (환율 1400). B 손절 01-07 시가 44, 환율 1390 → 2,564,784 (수수료 2,569 · SEC 72 · TAF 10 · 환전 1,285). end A 3,572,926, C 2,580,447 (환율 1420).

**가짜 모드 정답** (브라우저 QA·API 테스트, 갭 없음 → B 손절 시가 45)

| 프로필 (전략) | 큰 숫자 | 손익 | 비용 합계 |
|---|---|---|---|
| 미국 숙련·공격 (3, 30%, 10%) | **10,083,427원** | +83,427 (+0.83%) | 26,473 |
| 국내 숙련·공격 (3, 30%, 8%) | **9,145,329원** | −854,671 (−8.55%) | 14,815 |
| 국내 (3, 30%, 10%) — 국내 검증 실행 | 10,013,749원 | | 16,250 |
| 미국 (3, 30%, 12%) — 미국 검증 실행(손절 10→12) | 9,842,297원 | | 26,103 |

미국 공격 일별 자산: 10,000,000 / 9,849,288 / 9,333,087 / 9,703,609 / 10,083,427. 제안 생성(B 손절, 마지막 종가 60 > 체결가 50)은 v1과 같이 나온다.
옛 정답 10,030,000(S3a)은 v1 실행 행·`b84911d` 테스트의 값으로만 남는다. 테스트에서 이 숫자를 쓰는 파일: `test_backtest.py`, `test_routes.py`, `test_history.py`, `test_home.py`, `test_proposals.py`, `test_validate_approve.py`, `test_rollback.py`, `test_auto_apply.py`, `apps/web/src/proposals/compare.test.mjs` → v2 정답으로 바꾼다.

## 11. 꼭 필요한 테스트

| # | 테스트 | 확인 |
|---|---|---|
| 1 | 단위 픽스처 국내 S=10, S=8, 미국 S=10 | 10절 표의 일별 자산·매매 전부, 정수 |
| 2 | 검산 | `equity[-1] = 현금 + Σ end`, `summary.gross_final − costs.total = final`, `costs.total = Σ trades costs.total`, 항목 합 = total |
| 3 | 마지막 날 판단 | 국내 S=8의 C: stop 행 없음, end.pending 있음 |
| 4 | 시가 None | 매수일 None → 다음 시가 있는 날 체결 / 손절 체결일 None → 다음 날 / 끝까지 None → stop은 end.pending, buy는 skip(no_open) |
| 5 | 예산 < 1주 | skip(budget), 현금 그대로, 자산 = 기준 금액 |
| 6 | 정수 주 최대성 | 몇 가지 가격·비용에서 `buy_amount(n) ≤ B < buy_amount(n+1)` |
| 7 | 비용 행 바뀜 | 거래세 2022-12-29 매도 23bp, 2023-01-02 매도 20bp (사본 표 사용) |
| 8 | TAF 상한 | 큰 주 수에서 cap 적용 |
| 9 | 환율 규칙 | d 당일 환율 봉을 바꿔도 d 결과 불변, 8일 넘게 빈 환율 → NoFxRate, 국내 fx_rate null |
| 10 | 결정성 | 같은 입력 두 번 = 같은 결과 |
| 11 | 달력 2일 미만 | NoTradingDays |
| 12 | 행 고르기 일치 | 모든 구간의 모든 날짜(또는 행 경계 ±1일)에서 엔진 선택 = `guardrails.cost_rows()` |
| 13 | 엔진 상수 = 가드레일 | `FILL`·`QUANTITY` = `conditions()` 값 |
| 14 | 경계 | backtest가 guardrails·prices를, 평가기가 backtest를 import 안 함 (기존 테스트 유지) |
| 15 | runs | v2 inputs 키 전부, `conditions_key` = `conditions()` 값, 국내 `fx: null`, as_of ≠ 첫 거래일 → PriceError |
| 16 | 옛 실행 읽기 | v1 모양 행을 직접 INSERT → `GET /api/runs/{id}`·latest·홈 그래프·판단 기록 200, `engine_version: 1` |
| 17 | 제안 | v2 실행 뒤 제안 생성됨, v1 행이면 None(시세 호출 0) |
| 18 | 검증 | v1 근거 → 409, v2 근거 같은 조건 → 실행, conditions_key만 다름 → 409 |
| 19 | 환율 시리즈 | `FX_SERIES`에 없는 id → PriceError, `fdr`·`fred_dexkous` 캐시 경로가 다름, `inputs.fx.series` = 가드레일 값 |
| 20 | 가짜 모드 API | 10절 가짜 정답 |
| 21 | 화면 | v2 실행에 "종가로 샀/팔았", "빼고 계산" 문구 0, v1 실행은 지금 문구 그대로 |

## 12. L1d / L1e 경계 (D146)

| L1d (이 스텝) | L1e로 |
|---|---|
| 엔진 v2(1~5절), 단위 테스트 | 구간 5개 실행·구간 고르기 |
| runs: conditions() 사용, bars·fx 받기, v2 inputs, as_of 검사 | `SAME_CONDITIONS` 5개 → `conditions_key` 하나로 정리 |
| 평가기 v2 (gross_final, costs_krw) | 비용 합계 줄, 펼치기의 비용 전후·항목, 계산 조건(체결 가정, 시작·끝 환율, 제외 항목) |
| 검증에 conditions_key 비교 추가 | 조건 키가 다른 옛 실행의 "돌려 보기" |
| proposals v2 경로 | `skip` 행 표시, 판단 기록에 체결가·판단 종가 둘 다 |
| Run.engine_version, v2에서 틀린 문구 막기 | `CacheMismatch` 따로 알림 |
| `FX_SERIES`(2행) + fx(series) + 캐시 경로 | `inputs.costs`에 `excluded` 목록 (로더에 읽기 추가) |

L1d가 반나절을 넘으면 "엔진 + 단위 테스트"(화면 변화 없음)와 "연결 + 문구 + QA"로 나눈다.

## 13. 사용자 질문

1. **백테스트 환율을 FRED 뉴욕 정오 환율로 바꿔도 될까요?** `guardrails/costs.yaml`의 `fx.source: fdr` → `fx.source: fred_dexkous`(주석: 뉴욕 정오 매입률, 날짜 < 거래일). 지금 값(야후)은 4~10월에 날짜가 하루 밀려 있어요. 승인 전에도 L1d는 야후로 돌고, 승인은 값 한 줄 커밋이에요.
