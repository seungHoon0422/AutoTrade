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
