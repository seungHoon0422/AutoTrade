# 결정 기록

`D<번호> 결정 | 이유 | 버린 대안`

| # | 결정 | 이유 | 버린 대안 |
|---|---|---|---|
| D1 | 모델 튜닝 대신 하네스 자기 수정 | 변경이 눈에 보이고 되돌릴 수 있음 | 파인튜닝 |
| D2 | 브로커: 한국투자증권 KIS Developers | REST+WebSocket, 모의 서버, 국내·해외 한 API, macOS 동작 | 키움 OCX(Windows 전용), IBKR(무거움) |
| D3 | 과거 시세: pykrx, FinanceDataReader | 키 없이 바로 사용, 리플레이용 | 공공데이터포털(하루 지연) |
| D4 | 평가기·리스크 한도는 AI 수정 불가 | 채점 기준 조작(reward hacking) 방지 | — |
| D5 | 변경은 한 번에 하나, 학습 기간·검증 기간 분리 | 효과 원인 추적, 과적합 방지 | 다중 동시 변경 |
| D6 | 루프 검증은 과거 데이터로 먼저 | 장이 닫혀 있어도 루프를 여러 번 돌릴 수 있음 | 실시간부터 연결 |
| D7 | **확정(S1)**: 하네스 버전은 DB에 사용자별 저장. `harness_versions` 1행 = 1버전, `files` 컬럼에 JSON `{상대경로: 파일 텍스트}` | 버전 단위로 한 번에 읽고 씀, diff = 두 dict 키 합집합에 파일별 `difflib.unified_diff`, 롤백 = 행 복사 | 사용자별 git(관리 부담), 파일별 행(조인·부분 버전 위험) |
| D8 | `harness_versions`는 추가만(UPDATE·DELETE 금지). 현재 버전 = 사용자별 최대 `version`, 롤백 = 과거 `files`를 복사한 새 버전 | trace가 가리키는 버전이 절대 안 바뀜(재현), 이력 보존 | `is_active` 플래그 UPDATE, 행 삭제 |
| D9 | DB는 `sqlite3` 표준 라이브러리, 시작 시 `CREATE TABLE IF NOT EXISTS` | 테이블 2개·쿼리 3개, 의존성 0 | SQLAlchemy 2.x(Postgres 전환 때 재검토), Alembic |
| D10 | 하네스 생성 = `harness/` 템플릿 텍스트 + `string.Template` 치환. 매핑 규칙은 `apps/api/app/harness_builder.py` 한 곳 | 주석·줄 순서가 보존돼 diff가 깨끗, 규칙 위치 단일 | YAML 로드→덤프(주석 소실·순서 흔들림), Jinja |
| D11 | `GET /api/agent`는 미생성 시 `200 {"agent": null}` | 404는 프록시·라우트 오류와 구분 불가 → 백엔드 장애를 "미진단"으로 오인 | 404 |
| D12 | 로컬 사용자 1명 = `users.id=1`, 시작 시 `INSERT OR IGNORE`. 라우트는 `current_user_id()` 의존성으로만 사용자 획득 | 로그인 도입 시 함수 하나만 교체 | user_id 하드코딩 산재 |
| D13 | `POST /api/onboarding`은 버전이 이미 있으면 `409` | 재진단은 범위 밖, 조용한 덮어쓰기 방지 | 덮어쓰기, 기존 것 200 반환 |
| D14 | `guardrails/`는 하네스 생성기가 읽지도 쓰지도 않음. 실행 모드 기본값 `paper`는 `guardrails/defaults.yaml`에만 | 하네스(AI 수정)와 한도·모드(사람만) 분리 | 하네스 `workflow.yaml`에 mode 넣기 |
| D15 | API: `apps/api/.venv`(Python 3.10), uvicorn `127.0.0.1:8000`, Vite 프록시 `/api`→`http://127.0.0.1:8000`, DB `apps/api/data/autotrade.db` | CORS 불필요, Node의 `localhost`→`::1` 해석 문제 회피 | CORS 허용, 저장소 루트에 DB |
| D16 | `harness_versions`에 `meta TEXT NOT NULL` 컬럼 1개 추가: JSON `{"profile": {...}, "basis": {...}}`. INSERT 때 서버 코드만 씀, 이후 불변(D8) | `files`(AI 수정 영역·S5 diff 대상)와 생성 기록 분리. 컬럼 하나라 키 추가로 확장(스키마 변경 없음) | `files`에 넣기(AI가 근거 수정 가능·diff 오염), 전용 컬럼 `basis`·`profile` 2개(확장마다 ALTER) |
| D17 | 프로필도 버전 스냅샷(`meta.profile`)에 둔다. 응답의 `profile`·`basis`는 `meta`에서만 읽고, `users` 프로필 칸은 "현재 프로필"로만 남김(응답에 안 씀) | 재진단·프로필 변경 뒤에도 과거 버전 설명이 안 바뀜(절대 규칙 4). 같은 컬럼이라 추가 비용 0 | `users` JOIN 유지(프로필 바뀌면 과거 버전 근거가 흔들림), 별도 profiles 이력 테이블 |
| D18 | 스키마 변경 = `PRAGMA user_version`(`SCHEMA_VERSION=2`). 시작 시 테이블이 있는데 버전이 다르면 `RuntimeError`로 멈추고 "로컬 DB 삭제" 안내. 기존 로컬 v1은 삭제 후 재온보딩 | 실사용자 없음·`*.db` gitignore. 채우기(UPDATE)는 D8 위반이자 오늘 규칙으로 과거 근거를 지어내는 것. NULL 폴백은 버그 경로를 영구 보존. 자동 삭제는 데이터 조용히 소실 | `ALTER ADD COLUMN` + 기존 행 UPDATE, NULL이면 재계산 폴백, 시작 시 DB 자동 삭제, Alembic(D9 유지) |
| D19 | `GET /api/agent/harness` = `200 {"harness": Agent + {"files": {경로: 텍스트}}}` / `200 {"harness": null}`. 파일 설명·순서·요약은 프론트(`harnessText.ts` + 기존 `KeyValues`), 백엔드는 가공 없이 원문만 | 한 번 호출로 머리(버전·시각)·요약(key_values)·숙련 기본 펼침(profile)·원문 다 해결. YAML 파서를 프론트에 안 들임, key_values 계산은 `harness_builder` 한 곳 유지 | `{version, created_at, files}`만 + 프론트가 `/api/agent` 추가 호출(로딩·오류 상태 2개), 프론트 YAML 파싱, 백엔드 요약 문구 생성 |
| D20 | 라우트 테스트 = FastAPI `TestClient`(+`httpx`, freeze 갱신). `conftest.py` 픽스처가 `monkeypatch.setenv("AUTOTRADE_DB", tmp_path/...)` 후 `with TestClient(app)`로 lifespan 실행 → 테스트마다 빈 DB | `db_path()`가 연결마다 env를 읽어 앱 재생성·의존성 override 불필요. 실제 DB 파일 안 건드림 | `app.dependency_overrides`로 연결 주입, 공유 테스트 DB + 정리, `:memory:`(연결마다 새 DB라 불가) |
| D21 | 잠긴 설정(실행 모드, 손실 한도) 표시는 `apps/api/app/guardrails.py`가 `guardrails/defaults.yaml`을 **읽기만** 해서 `GET /api/agent/harness` 응답의 `locked`로 내려준다. `harness_builder`는 여전히 guardrails를 모른다 | 화면에 "바꿀 수 없는 것"을 보여야 함. 읽기 전용 모듈 하나로 경계 유지 | 프론트 상수(ModeBadge처럼 하드코딩) |
| D22 | 메뉴 "하네스" → "내 에이전트", 경로 `/harness` → `/agent` (`/harness`는 `/agent`로 리다이렉트) | 사용자 언어. 하네스는 내부 용어 | 유지 |
| D23 | 하네스 변경 적용 방식: **기본 = 사람 승인(manual)**, 사용자가 켜면 **자동(auto)** — 에이전트가 결과를 보고 스스로 판단해 바로 적용. 자동이어도 모든 변경은 이력에 근거(trace)·판단 과정·결과(전후 성과)를 남긴다 | 사용자 요구(2026-12-07). 신뢰가 쌓이면 손을 떼게 | 항상 수동, 항상 자동 |
| D24 | 승인 방식(manual/auto) 설정은 **에이전트가 바꿀 수 없는 영역**에 둔다(하네스 `files` 밖, 사용자 설정). 자동이어도 guardrails 한도는 그대로 | 에이전트가 스스로 자동 모드를 켜면 승인 장치가 무력화됨 | 하네스 안에 저장 |
