# S5a 아키텍처 — 변경 제안 기록 + S5b~S6b 스키마 한 번에

결정 근거: `docs/DECISIONS.md` D48~D56 (D7·D8·D16·D18·D23·D24·D28·D33·D39·D42~D45 위에). 여기 없는 것은 만들지 않는다.
스키마는 S5a~S6b 몫까지 이번에 한 번만 바꾼다(D43). **구현은 각 스텝에서** — 아래 표의 "스텝" 열을 따른다.

## 0. 파일 위치

```
apps/api/app/
  db.py                  # SCHEMA_VERSION 3. 1절 스키마 전부 (S5a에서 한 번에)
  proposer.py            # 신규 S5a. 제안 생성기 = 순수 함수 (D51). L7 Critic이 이 파일을 교체
  proposals.py           # 신규 S5a. 제안 조립·저장·상태 전이 한 곳 (생성 → 거절 / S5b 검증·승인 / S5c 자동 적용)
  versions.py            # 신규 S5b. 새 버전 INSERT 한 곳 append() + 열린 제안 만료 (D54). S6a history(), S6b rollback()
  user_settings.py       # 신규 S5c. 자동 적용 스위치 읽기·쓰기 (D55)
  runs.py                # S5a: latest·by_id는 kind='backtest'만. S5b: execute_validation() 추가
  guardrails/changes.py  # 신규 S5a. 바꿀 수 있는 키·범위(S5a) + 자동 적용 문턱(S5c) (D52)
  routes.py              # 6절 API
```

import 방향 (테스트로 강제, 7절)
```
routes → proposals, versions, user_settings(쓰기는 routes만), runs
proposals → proposer, backtest, runs, versions, guardrails(.changes, .evaluate), user_settings(읽기만)
proposer     ✗ guardrails, db, runs, prices, proposals, versions, user_settings, sqlite3   (backtest·yaml·표준 라이브러리만)
guardrails.* ✗ backtest, harness_builder, proposer, proposals, runs, versions, user_settings (숫자·dict만 받는다)
```

## 1. 스키마 (D48) — `app/db.py`, `SCHEMA_VERSION = 3`

```sql
-- users 그대로

CREATE TABLE IF NOT EXISTS harness_versions (
  id          INTEGER PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id),
  version     INTEGER NOT NULL,
  parent_id   INTEGER REFERENCES harness_versions(id),            -- 직전 "지금" 버전 (되돌리기도 직전 버전)
  source      TEXT NOT NULL CHECK (source IN ('onboarding','proposal','rollback')),   -- 변경
  files       TEXT NOT NULL,
  meta        TEXT NOT NULL,                                       -- 2절
  created_at  TEXT NOT NULL,
  UNIQUE (user_id, version)
);

CREATE TABLE IF NOT EXISTS runs (
  id                  INTEGER PRIMARY KEY,
  user_id             INTEGER NOT NULL REFERENCES users(id),
  harness_version_id  INTEGER NOT NULL REFERENCES harness_versions(id),   -- validation이면 제안의 기준 버전
  kind                TEXT NOT NULL CHECK (kind IN ('backtest','validation')),   -- 변경
  proposal_id         INTEGER REFERENCES proposals(id),                    -- 추가. validation만
  inputs              TEXT NOT NULL,
  trades              TEXT NOT NULL,
  equity              TEXT NOT NULL,
  summary             TEXT NOT NULL,
  created_at          TEXT NOT NULL,
  CHECK ((kind = 'validation') = (proposal_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS runs_user ON runs(user_id, id);
CREATE UNIQUE INDEX IF NOT EXISTS runs_one_validation ON runs(proposal_id) WHERE proposal_id IS NOT NULL;

-- 제안 본문. 추가만, 불변 (D49)
CREATE TABLE IF NOT EXISTS proposals (
  id               INTEGER PRIMARY KEY,
  user_id          INTEGER NOT NULL REFERENCES users(id),
  base_version_id  INTEGER NOT NULL REFERENCES harness_versions(id),   -- 이 버전을 보고 만든 제안. 적용 = 이 버전 files + change
  evidence_run_id  INTEGER NOT NULL REFERENCES runs(id),               -- 근거 실행 (kind='backtest')
  evidence_trades  TEXT NOT NULL,      -- JSON [순번, ...]. 주소 = (evidence_run_id, 순번) (D39). 지금은 1개
  change           TEXT NOT NULL,      -- JSON {"file","path","from","to"}. 키 1개 (D50). sort_keys로 정규화
  diff             TEXT NOT NULL,      -- difflib.unified_diff(기준 files, 적용 files) 텍스트. 기록용, 응답에 안 넣음
  body             TEXT NOT NULL,      -- JSON {"problem","expected","risk","steps":[{"kind":"checked|found|so","text"}]}
  generator        TEXT NOT NULL,      -- 만든 것 이름@버전. 지금 "rule_stop_rebound@1"
  created_at       TEXT NOT NULL,
  UNIQUE (base_version_id, change)     -- 같은 버전에 같은 변경은 한 번만 (거절한 것 다시 안 냄)
);

-- 제안 상태 변화. 추가만. 행이 없으면 pending (D49)
CREATE TABLE IF NOT EXISTS proposal_events (
  id                  INTEGER PRIMARY KEY,
  proposal_id         INTEGER NOT NULL REFERENCES proposals(id),
  status              TEXT NOT NULL CHECK (status IN ('rejected','approved','auto_applied','held','expired')),
  actor               TEXT NOT NULL CHECK (actor IN ('user','auto')),
  applied_version_id  INTEGER REFERENCES harness_versions(id),   -- 적용 후 버전
  detail              TEXT NOT NULL,                             -- JSON. 3절
  created_at          TEXT NOT NULL,
  CHECK ((status IN ('rejected','approved')) = (actor = 'user')),
  CHECK ((status IN ('approved','auto_applied')) = (applied_version_id IS NOT NULL)),
  UNIQUE (proposal_id, status)
);
CREATE UNIQUE INDEX IF NOT EXISTS proposal_events_final ON proposal_events(proposal_id)
  WHERE status IN ('rejected','approved','auto_applied','expired');   -- 끝 상태는 하나뿐 (두 번 승인 불가)

-- 자동 적용 스위치 기록. 추가만. 행이 없으면 꺼짐 (D55)
CREATE TABLE IF NOT EXISTS auto_apply_log (
  id          INTEGER PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id),
  enabled     INTEGER NOT NULL CHECK (enabled IN (0, 1)),
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS auto_apply_log_user ON auto_apply_log(user_id, id);

PRAGMA user_version = 3;
```
- 모든 새 테이블 추가만(UPDATE·DELETE 없음). `runs`→`proposals`, `proposals`→`runs` 서로 참조는 SQLite에서 그대로 된다(FK는 DML 때 검사).
- `init_db()`의 멈춤 문구만 "지우고" → "다른 이름으로 옮기고"로 바꾼다(D18 동작은 그대로).

## 2. `harness_versions.meta` (D54)

```
onboarding  {"profile", "basis"}                                              (그대로)
proposal    {"profile", "basis", "proposal_id": int, "by": "user" | "auto"}
rollback    {"profile", "basis", "rollback_to": int(버전 번호), "by": "user"}
```
- `profile`·`basis`는 부모(proposal) / 대상(rollback) 버전 meta에서 그대로 복사. 진단 당시 근거라는 뜻은 그대로이고, 값이 왜 바뀌었는지는 `proposal_id`·`rollback_to`가 설명한다. `_current_agent()` 변경 없음.
- 무엇이 바뀌었나(손절 기준 10% → 12%)는 저장하지 않고 부모와 `key_values()`를 비교해 만든다(D7 diff).

## 3. 제안 상태 (D49)

```
pending ─┬─ rejected      (user)
         ├─ approved      (user, 검증 있어야, S5b)          applied_version_id
         ├─ auto_applied  (auto, 문턱 통과, S5c)           applied_version_id
         ├─ held          (auto, 문턱 미달, S5c) ─┬─ approved (user) / rejected (user)
         └─ expired       (auto, 버전이 바뀜)  ◀──┴─ expired
```
- 지금 상태 = 가장 큰 `proposal_events.id`의 status, 없으면 `pending`. 열린 제안 = pending·held. 사용자당 열린 제안 ≤ 1(코드).
- 전이 검사는 `proposals.py` 한 곳. 끝 상태 중복·actor 섞임은 DB 제약이 한 번 더 막는다.
- `detail`: held·auto_applied `{"rule": "final_gte_current", "current_final_krw", "proposed_final_krw"}` / expired `{"reason": "version_changed", "version": 새 버전}` / 나머지 `{}`.

## 4. 생성기와 문턱 (D51·D52)

`app/proposer.py` — 순수 함수, L7이 교체하는 자리
```python
GENERATOR = "rule_stop_rebound@1"

def propose(trades: list[dict], strategy: backtest.Strategy,
            last_closes: dict[str, float], names: dict[str, str]) -> dict | None:
    """같은 입력 = 같은 출력. 조건이 안 맞으면 None.
    규칙: 순번 순으로 첫 stop 거래 중 last_closes[code] > reason.entry_price 인 것 1건
          → change {"file": "strategy.yaml", "path": "portfolio.stop_loss_pct", "from": S, "to": S + 2}
    반환: {"change", "evidence_trades": [순번], "problem", "expected", "risk",
           "steps": [{"kind": "checked", ...}, {"kind": "found", ...}, {"kind": "so", ...}]}
    문구 예: problem "NVIDIA를 10% 내렸을 때 팔았는데, 기간 끝엔 산 값보다 20% 올라 있었어요."
            (오른 % = (끝 − 산 값) × 100 / 산 값, Decimal 정수 ROUND_HALF_UP)"""
```

`app/guardrails/changes.py` — AI가 못 고치는 쪽
```python
ALLOWED = {                        # strategy.yaml 키 → 허용 범위(정수, 양 끝 포함)
    "portfolio.stop_loss_pct": (1, 30),
    "portfolio.position_size_pct": (1, 50),
    "portfolio.max_positions": (1, 10),    # 종목 후보 10개 (D30)
}
class ChangeRejected(Exception): ...
def check_change(change: dict) -> None:
    """file == "strategy.yaml", path ∈ ALLOWED, from·to 정수(bool 제외), from != to, to 범위 안. 아니면 ChangeRejected."""

AUTO_APPLY_RULE = "final_gte_current"
def auto_apply_allows(current_final_krw: int, proposed_final_krw: int) -> bool:   # S5c
    return proposed_final_krw >= current_final_krw
```

`app/proposals.py` 생성 흐름 — `after_run(conn, user_id, run_id, source)`, `POST /api/runs` 안에서 run 커밋 **뒤** 별도 트랜잭션
```
1. 열린 제안(pending·held)이 있으면 끝
2. run 행 + 기준 버전 files 읽기. strategy = backtest.parse_strategy(...)
3. prices = source.closes(inputs 그대로). prices_hash != inputs.prices.hash 거나 PriceError면 끝 (제안 없음)
   last_closes = 각 code의 equity 마지막 날짜 종가 (엔진 "end"와 같은 날)
4. draft = proposer.propose(...). None이면 끝
5. guardrails.changes.check_change(draft.change)      ChangeRejected → 끝 (저장 거부)
6. new_files = apply_change(files, change)            # strategy.yaml에서 `  stop_loss_pct: 10` 줄이 정확히 1개일 때 값만 교체 (D50)
   backtest.parse_strategy(new_files["strategy.yaml"])   StrategyError → 끝
7. INSERT proposals (diff = unified_diff). UNIQUE(base_version_id, change) 충돌 → 끝 (이미 낸 제안)
8. (S5c) user_settings.auto_apply_enabled()면 validate → 문턱 → 적용(auto_applied) 또는 held
```
"끝"은 예외 없이 조용히 끝나고 run 응답(201)은 그대로다.

## 5. 검증 실행과 승인·되돌리기 (D53·D54) — S5b·S5c·S6b 구현

검증 `runs.execute_validation(conn, user_id, proposal, source)` (S5b)
- files = `apply_change(기준 버전 files, change)`, 그 밖은 `execute()`와 같은 경로. INSERT `kind='validation'`, `harness_version_id = base_version_id`, `proposal_id`.
- 근거 실행과 `inputs`의 `engine_version`, `period`, `capital_krw`, `universe_as_of`, `prices.source`가 하나라도 다르면 **INSERT 없이** `ConditionsChanged`. 다른 건 diff 하나뿐(절대 규칙 3).
- "지금" 숫자 = 근거 실행 `summary`, "제안대로" = 검증 실행 `summary`. 제안당 검증 1번(`runs_one_validation`).
- `runs.latest()`·`by_id()`는 `kind='backtest'`만 본다. 검증 실행은 제안 응답으로만 보인다. (S5a에서 바로 적용)

새 버전 `versions.append(conn, user_id, files, source, meta) -> 새 행` (S5b, 한 트랜잭션 안에서 호출)
- version = 최대 + 1, parent_id = 지금 버전 id. 같은 트랜잭션에서 base_version_id가 새 버전이 아닌 열린 제안마다 `expired`(auto) 행.
- 승인: 기준 버전이 지금 버전이어야(아니면 `stale`), 검증 실행이 있어야(아니면 `not_validated`, D42). `append(source='proposal', meta.by='user')` + `approved` 행.
- 자동 적용(S5c): 검증 → `auto_apply_allows(근거 final, 검증 final)` → 참이면 `append(meta.by='auto')` + `auto_applied`, 거짓이면 `held`. 둘 다 detail에 비교 값.
- 되돌리기(S6b): `files` = 대상 버전 files **글자 그대로**, `append(source='rollback', meta={대상 profile·basis, rollback_to, by:'user'})`. 대상이 지금 버전이거나 files가 지금과 같으면 409.
- 지금 버전 = 최대 `version` (D8 그대로). 기존 행 UPDATE 없음.

## 6. API (D56)

```
GET  /api/proposals/latest                 S5a  200 {"proposal": Proposal | null}   가장 최근 제안 1건(상태 무관). 링크 판단도 이것
POST /api/proposals/{id}/reject            S5a  200 {"proposal"}   404 proposal_not_found / 409 not_open
POST /api/proposals/{id}/validate          S5b  201 {"proposal"}   409 not_open / already_validated / conditions_changed / strategy_invalid, 503 prices_unavailable
POST /api/proposals/{id}/approve           S5b  200 {"proposal", "agent"}   409 not_open / not_validated / stale
PUT  /api/settings/auto-apply  {"enabled"} S5c  200 {"settings": {"auto_apply": bool}}   값이 바뀔 때만 auto_apply_log 1행
GET  /api/agent/harness                    S5c  기존 응답에 형제 키 추가: {"harness": ..., "settings": {"auto_apply": bool}}
GET  /api/agent/history                    S6a  200 {"versions": [HistoryItem]}  최신순, 에이전트 없으면 []
POST /api/agent/rollback  {"to_version"}   S6b  201 {"agent"}   409 no_agent / invalid_target / no_change
POST /api/runs, GET /api/runs/latest, GET /api/runs/{id}   모양 그대로. 안에서 after_run 호출, 조회는 backtest만
```
```ts
type Summary = { final_krw: number; pnl_krw: number; pnl_pct: number };
type Proposal = {
  id: number; created_at: string; base_version: number;          // 버전 번호
  status: "pending" | "rejected" | "approved" | "auto_applied" | "held" | "expired";
  decided: { by: "user" | "auto"; at: string; applied_version: number | null } | null;
  change: { key: "max_positions" | "position_size_pct" | "stop_loss_pct"; from: number; to: number };
  position_krw: number;                                         // 근거 실행 capital × position_size_pct / 100 (금액 설명용)
  problem: string; expected: string; risk: string;
  steps: { kind: "checked" | "found" | "so"; text: string }[];
  evidence: { run_id: number; t: number }[];                    // → /decisions?run={run_id}&t={t}
  validation: { run_id: number; current: Summary; proposed: Summary } | null;   // S5b부터
};
type HistoryItem = {
  version: number; created_at: string; source: "onboarding" | "proposal" | "rollback";
  by: "user" | "auto" | null;                                   // onboarding = null
  changes: { key: string; from: number; to: number }[];         // 부모와 key_values 비교, onboarding = []
  rollback_to: number | null;
  proposal: Pick<Proposal, "id" | "problem" | "steps" | "evidence" | "validation"> | null;
  after: (Summary & { run_id: number }) | null;                 // 이 버전의 가장 최근 backtest (validation 제외)
};
```
diff 텍스트·generator·detail 원문은 응답에 넣지 않는다(원문 노출 금지). 되돌리기 줄의 "그 버전의 마지막 결과"는 프론트가 같은 목록의 대상 버전 `after`를 쓴다.

## 7. 테스트 경계 (D52·D55) — `tests/test_routes.py`의 `test_import_boundaries` 확장

```
기존 유지 + 추가:
- proposer.py import에 guardrails·db·runs·prices·proposals·versions·user_settings·sqlite3 부분문자열 없음
- guardrails/*.py import에 proposer·proposals·runs·versions·user_settings 없음
- app/*.py AST에서 이름 "set_auto_apply"(Name·Attribute)를 쓰는 곳 = routes.py(호출)·user_settings.py(정의)뿐  [S5c]
- 소스 문자열 "INSERT INTO auto_apply_log" = user_settings.py뿐                                  [S5c]
- 소스 문자열 "INSERT INTO harness_versions" = routes.py(진단)·versions.py뿐                        [S5b]
- 소스 문자열 "INSERT INTO proposal_events" = proposals.py·versions.py(만료)뿐
```
DB 제약 테스트(S5a): 같은 제안에 끝 상태 2행 → IntegrityError, `approved`+`actor='auto'` → IntegrityError, 같은 (base_version_id, change) 2번 → IntegrityError.

## 8. 기존 로컬 DB (D48, D18·D33 전례)

- 지금 `apps/api/data/autotrade.db`: user_version 2, v1 1행(중급·안정·미국), runs 1행. v3 서버는 시작 시 `RuntimeError`로 멈춘다.
- **오케스트레이터가** `autotrade.db` → `autotrade.s5a-backup.db`로 이름만 바꾸고, 서버 재시작 후 같은 답(중급·안정·미국)으로 다시 진단한다. 삭제하지 않는다.
- 개발자는 `apps/api/data/` 아래 DB 파일을 지우거나 옮기지 않는다. 테스트는 tmp DB(conftest), QA는 `AUTOTRADE_DB` 새 파일(D34).

## 하지 않음
제안 여러 건 동시, 제안 직접 고치기, 잠긴 설정 제안, LLM Critic, 범위·문턱의 `guardrails/` 파일 이동(사용자 요청 시), 정식 자동 적용 기준·자동 롤백(L6), 제안 목록·`GET /api/proposals/{id}`, 버전 비교 고르기, 파일 원문 diff 응답, 일반 key-value 설정 테이블.
