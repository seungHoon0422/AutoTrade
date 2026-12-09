# autoTrade

사용자마다 맞춤 하네스를 만들어 자동매매하는 AI. 지금은 **모의투자 화면 단계**예요. 실제 주문 코드는 없어요.

자세한 규칙은 [AGENTS.md](AGENTS.md), 진행 상황은 [docs/PROGRESS.md](docs/PROGRESS.md)에 있어요.

## 빠르게 실행

필요한 것: **Python 3.10 이상**, **Node 20 이상** (macOS 또는 Linux. Windows는 WSL에서)

```bash
git clone https://github.com/seungHoon0422/AutoTrade.git
cd AutoTrade
./scripts/run.sh fake
```

브라우저에서 http://localhost:5173 을 열어요. 끌 때는 `Ctrl+C`예요.

처음 실행할 때는 패키지를 설치하느라 1~3분 걸려요. 두 번째부터는 바로 떠요.

## 실행 모드

| 명령 | 시세 | 토스 키 | 쓰는 DB |
|---|---|---|---|
| `./scripts/run.sh fake` | 가짜 시세 (고정 데이터) | 필요 없어요 | `apps/api/data/autotrade.fake.db` |
| `./scripts/run.sh` | 토스 실제 시세 (읽기 전용) | 필요해요 | `apps/api/data/autotrade.db` |

포트를 바꾸려면 앞에 붙여요.

```bash
API_PORT=8001 WEB_PORT=5174 ./scripts/run.sh fake
```

## 토스 키 넣기 (실제 시세)

1. 처음 `./scripts/run.sh`를 실행하면 `apps/api/.env`가 생겨요. 샘플은 [apps/api/.env.example](apps/api/.env.example)이에요.
2. `TOSS_CLIENT_ID`, `TOSS_CLIENT_SECRET`을 채워요.
3. 토스증권 Open API 설정에서 **지금 PC의 공인 IP**를 허용 목록에 넣어요. 공인 IP는 `curl -s https://api.ipify.org`로 볼 수 있어요.

주의할 점

- `.env`는 커밋되지 않아요. 키를 다른 곳에 붙여 넣지 마세요.
- 토스는 **클라이언트당 토큰이 하나만 유효**해요. 같은 키로 두 PC(예: 집과 회사)에서 동시에 띄우면 서로 토큰을 끊어요. 한 곳에서만 켜 두세요.
- 토스 데이터는 키 주인 본인만 볼 수 있어요. 화면을 다른 사람에게 공개하거나 배포하지 마세요.
- 키가 비어 있으면 지수 줄 말고는 화면이 거의 비어요. 키 없이 볼 때는 `fake`로 띄워요.

## 화면 주소

| 주소 | 화면 |
|---|---|
| `/` | 홈 |
| `/stocks` | 종목 표 (국내/미국) |
| `/stocks/kr/005930` | 종목 상세 (예: 삼성전자) |
| `/simulation` | 모의 실행 |
| `/decisions` | 판단 기록 |
| `/agent` | 에이전트와 하네스 |
| `/onboarding` | 처음 설정 |

## 직접 실행 (스크립트 없이)

```bash
# 백엔드
cd apps/api
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
AUTOTRADE_PRICES=fake AUTOTRADE_DB=data/autotrade.fake.db \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
# 프론트 (다른 터미널)
cd apps/web
npm ci
npm run dev
```

실제 시세로 띄우려면 백엔드 명령에서 `AUTOTRADE_PRICES`와 `AUTOTRADE_DB`를 빼요.

## 테스트

```bash
cd apps/api && .venv/bin/pytest -q
```

```bash
node --test apps/web/src/*/*.test.mjs
```

```bash
cd apps/web && npm run build
```

## 폴더

| 경로 | 내용 |
|---|---|
| `apps/web/` | 프론트 (React + TypeScript + Vite) |
| `apps/api/` | 백엔드 (FastAPI + SQLite) |
| `apps/api/app/providers/` | 시세 공급자 (토스, FDR, 가짜). 공통 인터페이스로 갈아끼워요 |
| `harness/` | 하네스 템플릿 |
| `guardrails/` | 리스크 한도와 평가기. AI가 고치지 않아요 |
| `docs/` | 진행판, 결정 기록, 디자인 규칙, 스크린샷 |
| `scripts/run.sh` | 설치와 실행 |
