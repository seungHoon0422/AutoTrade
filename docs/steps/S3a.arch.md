# S3a 아키텍처 — 백테스트 엔진 + 시세 공급자 + 실행 기록

결정 근거: `docs/DECISIONS.md` D25~D36. 아래를 그대로 따른다. 여기 없는 것은 만들지 않는다.
정답 숫자(픽스처 표, 10,030,000원)는 `docs/steps/S3a.spec.md`가 기준이다.

## 0. 파일 위치

```
apps/api/app/
  backtest.py            # 신규. 엔진(순수 함수) + strategy 파서. IO·DB·guardrails import 금지 (D25)
  prices.py              # 신규. PriceSource 인터페이스 + FdrPrices(파일 캐시) + FakePrices + price_source() (D26·D27·D34)
  runs.py                # 신규. 실행 1회 조립: 하네스 읽기 → 조건·종목 → 시세 → 엔진 → 평가 → INSERT, 응답 변환
  guardrails/            # 기존 guardrails.py를 패키지로 이동 (git mv app/guardrails.py app/guardrails/__init__.py) (D29)
    __init__.py          #   locked() 그대로 + backtest() + universe(market) 추가. 읽기 전용
    evaluate.py          #   평가기. S3a는 summary()만. S3c 지표가 여기에 들어온다
  db.py                  # runs 테이블 추가 (SCHEMA_VERSION 2 유지, D33)
  routes.py              # POST /api/runs, GET /api/runs/latest 추가
  main.py                # lifespan에 가짜 시세 모드 가드 추가 (D34)
apps/api/fixtures/
  fake_prices.json       # 신규. 가짜 시세 픽스처 (서버 가짜 모드 + pytest 공용)
apps/api/data/prices/    # 시세 캐시 (gitignore). 자동 생성
guardrails/
  backtest.yaml          # 신규. 기간·기준 금액
  universe.yaml          # 신규. 시장별 시가총액 상위 10 스냅샷
  README.md              # 새 파일 2개 + 코드 경계(app/guardrails/) 한 줄씩 추가
harness/strategy.yaml    # universe.pick, entry 키 추가 (D31)
.gitignore               # apps/api/data/prices/ 추가
```

`app/guardrails/__init__.py`로 옮길 때 경로 깊이가 한 단계 늘어난다: `Path(__file__).resolve().parents[4] / "guardrails"`.
`from . import guardrails` / `guardrails.locked()` 호출부는 그대로 동작한다.

import 방향 (테스트로 강제, 5절 케이스 12):
```
routes → runs → backtest, prices, guardrails(.evaluate), harness 행(DB)
harness_builder  ✗ guardrails      (D14 그대로)
backtest         ✗ guardrails, prices, db, runs   (순수 함수)
guardrails.*     ✗ backtest, harness_builder      (평가기는 엔진 출력 숫자만 받는다)
```

## 1. 하네스 템플릿 (D31) — `harness/strategy.yaml`

```yaml
# 전략 파라미터 — AI 수정 가능. 리스크 한도·평가 기간은 guardrails/
profile: {experience: ${experience}, risk: ${risk}, market: ${market}}
universe: {market: ${market}, currency: ${currency}, pick: market_cap_top}  # 후보 목록에서 시가총액 큰 순서로 max_positions개
entry: first_day_equal  # 기간 첫 거래일 종가에 종목마다 position_size_pct씩 사고, 이후 손절만
portfolio:
  max_positions: ${max_positions}
  position_size_pct: ${position_size_pct}
  stop_loss_pct: ${stop_loss_pct}
```
- `harness_builder.py` 변경 없음(새 자리표시자 없음). `key_values()` 그대로.
- 허용 값: `entry ∈ {first_day_equal}`, `universe.pick ∈ {market_cap_top}`. 그 밖은 `StrategyError`.

## 2. 가드레일 파일 (D29·D30)

`guardrails/backtest.yaml`
```yaml
# AI·하네스 생성기 수정 금지. 사람 커밋만.
# 백테스트 평가 조건. 하네스가 고르면 좋은 구간만 골라 성과를 부풀릴 수 있어 여기 둔다 (D29)
period: {start: "2025-01-02", end: "2025-12-31"}
capital_krw: 10000000
```

`guardrails/universe.yaml` — 코드는 **반드시 따옴표 문자열**(`005930`을 따옴표 없이 쓰면 YAML이 숫자로 읽는다)
```yaml
# AI·하네스 생성기 수정 금지. 사람 커밋만.
# 시장별 시가총액 상위 10 스냅샷. 기준: as_of 종가 시가총액, 큰 순서.
# 미래 정보를 쓰지 않도록 as_of는 backtest.yaml period.start와 같아야 한다 (로더가 검사).
# 출처: KRX 정보데이터시스템(국내), 공개 시가총액 순위(미국). 사람이 확인 후 커밋.
as_of: "2025-01-02"
kr:
  rule: KOSPI 보통주 (우선주·ETF·리츠 제외)
  symbols:
    - {code: "005930", name: 삼성전자}
    - {code: "000660", name: SK하이닉스}
    - {code: "373220", name: LG에너지솔루션}
    - {code: "207940", name: 삼성바이오로직스}
    - {code: "005380", name: 현대차}
    - {code: "068270", name: 셀트리온}
    - {code: "000270", name: 기아}
    - {code: "105560", name: KB금융}
    - {code: "035420", name: NAVER}
    - {code: "329180", name: HD현대중공업}
us:
  rule: S&P 500 구성 종목, 회사 단위 (주식 종류가 여럿이면 대표 1개)
  symbols:
    - {code: "AAPL", name: Apple}
    - {code: "NVDA", name: NVIDIA}
    - {code: "MSFT", name: Microsoft}
    - {code: "GOOGL", name: Alphabet}
    - {code: "AMZN", name: Amazon}
    - {code: "META", name: Meta Platforms}
    - {code: "TSLA", name: Tesla}
    - {code: "AVGO", name: Broadcom}
    - {code: "BRK-B", name: Berkshire Hathaway}
    - {code: "LLY", name: Eli Lilly}
```
개발자는 이 목록을 그대로 커밋한다. 순위 확인(특히 미국 4·5위, 국내 6~10위 근접)은 오케스트레이터 몫 — 국내는 일회성으로 `pykrx.stock.get_market_cap("20250102")`로 대조 가능(의존성에 넣지 않음).

로더 — `app/guardrails/__init__.py`
```python
BACKTEST_PATH = GUARDRAILS_DIR / "backtest.yaml"
UNIVERSE_PATH = GUARDRAILS_DIR / "universe.yaml"

def backtest() -> dict:      # {"period": {"start": str, "end": str}, "capital_krw": int}
def universe(market: str) -> dict:
    # {"as_of": str, "symbols": [{"code": str, "name": str}, ...]}  (파일 순서 = 시가총액 순)
    # 검사 → RuntimeError: as_of != backtest()["period"]["start"], code가 str 아님, code 중복
```

평가기 — `app/guardrails/evaluate.py`
```python
EVALUATOR_VERSION = 1

def summary(equity: list[tuple[str, int]], capital_krw: int) -> dict:
    """{"final_krw": int, "pnl_krw": int, "pnl_pct": float, "evaluator_version": 1}
    final_krw = equity[-1][1] (엔진이 이미 원 단위 정수로 반올림)
    pnl_krw   = final_krw - capital_krw
    pnl_pct   = Decimal(pnl_krw) * 100 / capital_krw 를 0.01 단위 ROUND_HALF_UP → float
    S3c: 승률·최대 낙폭·거래 수를 이 파일에 추가 (하네스·엔진은 이 값을 못 바꾼다)"""
```

## 3. 시세 공급자 (D26·D27·D34) — `app/prices.py`

```python
Bar = tuple[str, float]   # ("YYYY-MM-DD", 종가). 날짜 오름차순

class PriceError(Exception): ...          # 받기 실패 전부 이것 하나로

class PriceSource(Protocol):
    name: str                             # "fdr" | "fake" → runs.inputs.prices.source
    def closes(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[Bar]]:
        """codes 전부 성공해야 반환. 하나라도 실패하면 PriceError (부분 결과 없음)."""

class FdrPrices:
    name = "fdr"
    def __init__(self, cache_dir: Path = DEFAULT_CACHE_DIR, fetch: Callable[[str, str, str], list[Bar]] = _fdr_fetch): ...
    # closes():
    #   1. 캐시 파일 있는 code → 파일에서 읽음 (네트워크 없음)
    #   2. 없는 code만 fetch. 하나라도 예외/검사 실패 → PriceError, 아무 파일도 쓰지 않음
    #   3. 전부 성공한 뒤에만 새로 받은 code 파일을 쓴다 (tmp 파일 → os.replace)
    #   4. 이미 있는 캐시 파일은 절대 덮어쓰지 않는다 (write-once)

def _fdr_fetch(code: str, start: str, end: str) -> list[Bar]:
    import FinanceDataReader as fdr        # 지연 import: 앱 시작·테스트에서 pandas를 안 불러옴
    # df = fdr.DataReader(code, start, end); "Close" 열만 사용 (D26)
    # 날짜 start~end로 자르고, NaN 행 버림, float(close)
    # 검사 → PriceError: 빈 결과, close <= 0, 첫 날짜 > start+7일, 마지막 날짜 < end-7일
    # 그 밖의 모든 예외(네트워크 등)도 PriceError로 감싼다

class FakePrices:
    name = "fake"
    # FIXTURE_PATH = apps/api/fixtures/fake_prices.json 를 읽어 날짜 start~end로 잘라 반환
    # 캐시 읽기·쓰기 없음. fixture에 없는 code → PriceError

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "prices"

def price_source() -> PriceSource:        # FastAPI 의존성. 요청마다 env를 읽는다 (db_path()와 같은 방식)
    return FakePrices() if os.environ.get("AUTOTRADE_PRICES") == "fake" else FdrPrices()
```

캐시 파일 (D27)
```
경로: apps/api/data/prices/fdr/{market}/{code}_{start}_{end}.json      예) fdr/us/AAPL_2025-01-02_2025-12-31.json
내용: {"source": "fdr", "market": "us", "code": "AAPL", "start": "2025-01-02", "end": "2025-12-31",
       "fetched_at": "2026-12-07T13:00:00Z", "bars": [["2025-01-02", 243.85], ...]}
```
- 소스 이름이 경로 첫 칸이라 다른 소스와 섞이지 않는다. 가짜 모드는 캐시를 아예 쓰지 않는다.
- 나중에 원본 값이 소급 변경돼도 캐시가 이기며(재현 우선), 새로 받고 싶으면 사람이 파일을 지운다. 엔진·API는 캐시를 지우지 않는다.

시세 지문 (`runs.py`, D28)
```python
def prices_hash(prices: dict[str, list[Bar]]) -> str:
    blob = json.dumps({c: [[d, p] for d, p in bars] for c, bars in prices.items()},
                      sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()
```

가짜 픽스처 — `apps/api/fixtures/fake_prices.json` (S3a.spec.md 표의 A·B·C = 각 시장 1~3위, 4·5위는 늘 100)
```json
{
  "dates": ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08"],
  "closes": {
    "us": {"AAPL": [100, 95, 91, 110, 120], "NVDA": [50, 48, 45, 40, 60], "MSFT": [200, 210, 190, 185, 182],
           "GOOGL": [100, 100, 100, 100, 100], "AMZN": [100, 100, 100, 100, 100]},
    "kr": {"005930": [100, 95, 91, 110, 120], "000660": [50, 48, 45, 40, 60], "373220": [200, 210, 190, 185, 182],
           "207940": [100, 100, 100, 100, 100], "005380": [100, 100, 100, 100, 100]}
  }
}
```
4·5위가 평평해서 종목 수 4·5 프로필도 돌아가며, 손익은 1~3위에서만 생긴다.

## 4. 엔진 (D25) — `app/backtest.py`

```python
ENGINE_VERSION = 1

class StrategyError(Exception): ...       # 키 없음·허용 밖 값. 기본값으로 채우지 않는다

@dataclass(frozen=True)
class Strategy:
    market: str             # universe.market
    pick: str               # universe.pick
    entry: str              # entry
    max_positions: int      # portfolio.*
    position_size_pct: int | float
    stop_loss_pct: int | float

def parse_strategy(strategy_yaml: str) -> Strategy:
    """저장된 strategy.yaml 텍스트 → Strategy. 키 하나라도 없으면 StrategyError(키 경로).
    검사: entry·pick 허용 값, max_positions ≥ 1, 0 < position_size_pct, 0 < stop_loss_pct < 100,
          max_positions × position_size_pct ≤ 100"""

def pick_symbols(strategy: Strategy, candidates: list[dict]) -> list[dict]:
    """market_cap_top: candidates[:max_positions]. 후보가 모자라면 StrategyError."""

def run(strategy: Strategy, prices: dict[str, list[Bar]], codes: list[str], capital_krw: int) -> dict:
    """순수 함수. 같은 입력 = 같은 출력. 반환:
    {"trades": [Trade, ...], "equity": [["YYYY-MM-DD", int원], ...]}"""
```

계산 규칙 (모두 `Decimal`, 가격은 `Decimal(repr(close))`)
```
달력      = codes 전부에 종가가 있는 날짜의 교집합, 오름차순. 비면 StrategyError가 아니라 PriceError
D1       = 달력 첫날. 종목마다 금액 = capital × P / 100, 수량 = 금액 / D1 종가 (소수 수량, 원화 기준 가상 수량)
현금      = capital − Σ금액 (이자 없음)
손절      = D2부터 매일, 보유 중인 종목이  종가 × 100 ≤ 산 값 × (100 − S)  이면 그날 종가로 전량 매도
            (정확히 −S%도 손절. 기준은 산 값, 최고가 아님. 판 자리는 다시 채우지 않음)
일별 자산  = 현금 + Σ(보유 수량 × 그날 종가) → 원 단위 ROUND_HALF_UP 정수
마지막 날  = 남은 종목마다 "end" 기록(평가일 뿐 매도 아님, 현금 변화 없음)
```

Trade (JSON 한 건)
```json
{"date": "2025-01-02", "code": "AAPL", "action": "buy",  "price": 100.0, "shares": 30000.0, "amount_krw": 3000000,
 "reason": {"entry": "first_day_equal", "position_size_pct": 30}}
{"date": "2025-01-06", "code": "NVDA", "action": "stop", "price": 45.0,  "shares": 60000.0, "amount_krw": 2700000,
 "reason": {"entry_price": 50.0, "stop_loss_pct": 10, "threshold": 45.0}}
{"date": "2025-01-08", "code": "AAPL", "action": "end",  "price": 120.0, "shares": 30000.0, "amount_krw": 3600000,
 "reason": {}}
```
`action ∈ {buy, stop, end}`. `amount_krw`은 원 단위 ROUND_HALF_UP 정수, `price`·`shares`는 float.

브로커 인터페이스는 이번에 만들지 않는다. 체결(= 그날 종가)은 `run()` 안 한 곳에만 둔다 (D36).

## 5. 실행 기록 (D28·D33) — `app/db.py`

```sql
CREATE TABLE IF NOT EXISTS runs (
  id                  INTEGER PRIMARY KEY,
  user_id             INTEGER NOT NULL REFERENCES users(id),
  harness_version_id  INTEGER NOT NULL REFERENCES harness_versions(id),
  kind                TEXT NOT NULL CHECK (kind IN ('backtest')),
  inputs              TEXT NOT NULL,   -- JSON. 재현에 필요한 입력 전부 (아래)
  trades              TEXT NOT NULL,   -- JSON [Trade]. 엔진 출력
  equity              TEXT NOT NULL,   -- JSON [["YYYY-MM-DD", int], ...]. 엔진 출력 (S3b 그래프)
  summary             TEXT NOT NULL,   -- JSON. 평가기 출력 (S3c가 키 추가)
  created_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_user ON runs(user_id, id);
```
- 추가만(INSERT). UPDATE·DELETE 없음 (D8과 같은 원칙). 같은 버전으로 다시 돌리면 새 행.
- `SCHEMA_VERSION = 2` 그대로, `PRAGMA user_version = 2` 그대로 (테이블 추가만이라 D33).

`inputs` JSON
```json
{"engine_version": 1,
 "period": {"start": "2025-01-02", "end": "2025-12-31"}, "capital_krw": 10000000,
 "market": "us", "universe_as_of": "2025-01-02",
 "strategy": {"entry": "first_day_equal", "pick": "market_cap_top",
              "max_positions": 3, "position_size_pct": 30, "stop_loss_pct": 10},
 "symbols": [{"code": "AAPL", "name": "Apple"}, {"code": "NVDA", "name": "NVIDIA"}, {"code": "MSFT", "name": "Microsoft"}],
 "prices": {"source": "fdr", "hash": "sha256:..."}}
```
`strategy`는 조회 편의용 사본이다. 원본은 `harness_version_id`가 가리키는 `files["strategy.yaml"]`.

조립 — `app/runs.py`
```python
def execute(conn, user_id: int, source: PriceSource) -> dict:   # → Run (응답 모양)
    # 1. 최신 harness_versions 행 (없으면 NoAgent)
    # 2. strategy = backtest.parse_strategy(files["strategy.yaml"])          StrategyError
    # 3. cond = guardrails.backtest(); uni = guardrails.universe(strategy.market)
    # 4. symbols = backtest.pick_symbols(strategy, uni["symbols"])            StrategyError
    # 5. prices = source.closes(market, codes, start, end)                    PriceError
    # 6. out = backtest.run(...); summ = evaluate.summary(out["equity"], cond["capital_krw"])
    # 7. INSERT runs 1행 (with conn:) → to_run(row)
    # 예외가 나면 INSERT 없음. 캐시는 3절 규칙으로 이미 all-or-nothing

def latest(conn, user_id: int) -> dict | None   # 사용자의 가장 큰 runs.id 한 행 → to_run, 없으면 None
def to_run(row) -> dict                         # 아래 Run 모양. symbols[].stopped_on은 trades의 stop에서 뽑는다
```

## 6. API 계약 (D32)

```
POST /api/runs                       본문 없음. 동기 실행
  201 {"run": Run}                   같은 버전에 이전 실행이 있어도 매번 새로 계산해 새 행 (덮어쓰기·재사용 없음)
  409 {"detail": "no_agent"}         에이전트 없음
  409 {"detail": "strategy_invalid"} 저장된 strategy.yaml 키 없음·허용 밖 값 (예: S3a 이전 v1)
  503 {"detail": "prices_unavailable"}  시세 받기 실패. runs·캐시 저장 0

GET /api/runs/latest
  200 {"run": Run | null, "conditions": {"period": {"start", "end"}, "capital_krw": int}}
      conditions = 지금 guardrails/backtest.yaml (결과 없을 때 h2용). run 안의 값은 그 실행 당시 값

Run = {
  "id": int, "created_at": "ISO UTC Z", "harness_version": int,      # harness_versions.version
  "market": "us" | "kr",
  "period": {"start": str, "end": str}, "capital_krw": int,
  "strategy": {"max_positions", "position_size_pct", "stop_loss_pct", "entry", "pick"},
  "symbols": [{"code": str, "name": str, "stopped_on": "YYYY-MM-DD" | null}],   # 시가총액 순
  "summary": {"final_krw": int, "pnl_krw": int, "pnl_pct": float},
  "price_source": "fdr" | "fake"
}
trades·equity·prices hash는 응답에 넣지 않는다 (S3b·S4에서 필요할 때 추가).
```
```python
@router.post("/runs", status_code=201)
def post_run(user_id: int = Depends(current_user_id),
             source: PriceSource = Depends(prices.price_source)) -> dict: ...
# 동기 def (FastAPI 스레드풀). 1년 × 최대 5종목: 첫 실행은 종목당 요청 1번(수 초), 이후 캐시로 즉시.
```
프론트 (`apps/web/src/api.ts`)
```ts
export async function postRun(): Promise<Run>             // 이 호출만 timeout 60_000
export async function getLatestRun(): Promise<{ run: Run | null; conditions: Conditions }>  // 기존 8초
// 판정: 201 → run / 503 && detail === "prices_unavailable" → "시세를 받지 못했어요" 상태
//       timeout(abort) → 같은 "시세를 받지 못했어요" 상태 / 그 밖(fetch 예외·5xx·409) → ErrorLine
// 503은 detail로 구분한다 (프록시가 백엔드 꺼짐을 5xx로 돌려줄 수 있음)
// 스펙 정답 "+0.30%": pnl_pct 0.3이 오므로 formatSignedPct는 0이 아니면 소수 둘째 자리 고정
```

## 7. 가짜 시세 모드 (D34) — QA 브라우저 대조용

```bash
cd apps/api
AUTOTRADE_PRICES=fake AUTOTRADE_DB=data/qa-fake.db .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
# /onboarding 에서 숙련·공격·미국 → /simulation "시작" → 10,030,000원 / +30,000원 / +0.30%
```
- `price_source()`가 `FakePrices`를 돌려준다. 캐시 폴더를 읽지도 쓰지도 않는다.
- **기본 DB로는 시작 거부**: `main.py` lifespan에서 `init_db()` 전에
  ```python
  if os.environ.get("AUTOTRADE_PRICES") == "fake" and db_path().resolve() == DEFAULT_DB_PATH.resolve():
      raise RuntimeError("가짜 시세 모드는 AUTOTRADE_DB를 따로 지정해야 합니다 (D34)")
  ```
  runs는 지울 수 없으므로(추가만) 가짜 결과가 실제 DB에 섞이는 길을 막는다.
- 가짜로 만든 행은 `inputs.prices.source = "fake"`, 응답 `price_source = "fake"`. 화면은 이 값으로 아무것도 바꾸지 않는다.
- QA가 끝나면 `data/qa-fake.db`는 그냥 둬도 된다 (`*.db` gitignore).

## 8. 기존 로컬 DB (D33)

- 지금 `apps/api/data/autotrade.db`: user_version 2, v1 1행(중급·안정·미국), strategy.yaml에 `entry`·`universe.pick` 없음.
- 스키마는 그대로 열린다(runs는 `CREATE TABLE IF NOT EXISTS`로 추가). 하지만 이 v1으로 POST하면 `409 strategy_invalid`.
- 처리: **오케스트레이터가** `autotrade.db` → `autotrade.s3a-backup.db`로 이름만 바꾸고, 서버 재시작 후 같은 답(중급·안정·미국)으로 다시 진단한다.
- **개발자는 `apps/api/data/` 아래 DB 파일을 지우거나 이름을 바꾸지 않는다.** 개발·테스트는 tmp DB(conftest)나 `AUTOTRADE_DB`로 따로 지정한 파일만 쓴다.

## 9. 의존성 (D35)

```bash
cd apps/api
.venv/bin/pip install finance-datareader==0.9.202     # Python 3.10에서 해석 확인됨: pandas 2.3.3, numpy 2.2.6 등
.venv/bin/pip freeze > requirements.txt
```
`.gitignore`에 추가:
```
apps/api/data/prices/
```

## 10. 테스트 (네트워크 없음)

`conftest.py` — 기존 `client` 픽스처에 한 줄
```python
monkeypatch.setenv("AUTOTRADE_PRICES", "fake")   # 라우트 테스트는 기본으로 픽스처 시세
```
실패·캐시 테스트는 `app.dependency_overrides[prices.price_source] = lambda: FdrPrices(tmp_path / "prices", fetch=가짜함수)`로 바꾸고 끝나면 `app.dependency_overrides.clear()`.

`tests/test_backtest.py` (엔진, 숫자는 S3a.spec.md)
```
1 스펙 표 그대로        → equity 5개 = [10000000, 9880000, 9280000, 9775000, 10030000],
                          trades = buy 3 + stop 1(NVDA 자리, D3, 경계값 45) + end 2
2 손절 없음             → 10,330,000
3 모두 손절             → 8,200,000
4 첫날 매수 amount_krw  = 3,000,000 × 3
5 같은 입력 두 번       → 결과 dict 동일
6 parse_strategy: entry 없음 / universe.pick 없음 / portfolio 키 없음 → StrategyError (기본값 없음)
7 parse_strategy: 허용 밖 entry, N×P > 100 → StrategyError
```
`tests/test_prices.py`
```
8  FdrPrices: 두 번째 closes()는 fetch 호출 0 (캐시)
9  FdrPrices: 3종목 중 하나 fetch 예외 → PriceError, 캐시 폴더에 파일 0
10 _fdr_fetch: monkeypatch한 fdr.DataReader(가짜 DataFrame) → Bar 변환·자르기·빈 결과 PriceError
```
`tests/test_routes.py` 추가
```
11 숙련·공격·미국 온보딩 → POST /api/runs 201, summary = 10030000 / 30000 / 0.3,
   symbols = AAPL·NVDA·MSFT, NVDA stopped_on = "2025-01-06"; 두 번째 POST도 201·같은 summary·id 증가
12 import 경계: backtest.py·harness_builder.py 소스에 "guardrails" import 없음, guardrails/ 소스에 backtest·harness_builder import 없음
13 GET /api/runs/latest: 실행 전 {"run": null, "conditions": {...backtest.yaml}}, 실행 후 마지막 run
14 POST 전 온보딩 없음 → 409 no_agent
15 S3a 이전 템플릿(entry·pick 없는 strategy.yaml)을 harness_versions에 직접 INSERT → 409 strategy_invalid, runs 0행
16 시세 실패 override → 503 prices_unavailable, runs 0행, 캐시 파일 0
17 가짜 모드 + AUTOTRADE_DB 미지정 → lifespan RuntimeError
18 universe.yaml: as_of == backtest.yaml period.start, 시장별 10개, code 모두 str, fake_prices.json이 시장별 상위 5 code를 모두 가짐
```
기존 30개는 수정하지 않는다(경로 이동으로 import가 깨지면 import 줄만 고친다).

## 하지 않음
브로커 인터페이스, 비동기 실행·작업 큐, 실행 목록·`?version=` 조회, 재실행(replay) API, 캐시 무효화 API, 지수·수수료·환율, 시세 스냅샷 전체를 DB에 저장, pykrx, DB 파일 삭제·이름 변경.
