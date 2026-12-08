# S9b 아키텍처 — 지수 5개와 원/달러

결정 근거: `docs/DECISIONS.md` D86~D90 (S9a.arch.md 위에, D41·D56·D71·D72·D76). DB 스키마 변경 없음. 여기 없는 것은 만들지 않는다.

## 0. 실측 (2026-12-08 00:30 UTC = 09:30 KST, finance-datareader 0.9.202)

| 코드 | 열 | 마지막 봉 | 메모 |
|---|---|---|---|
| `KS11`, `KQ11` | Close UpDown Comp Change Open High Low Volume Amount MarCap | 2026-12-07 | 소수 2자리. 오늘 봉은 장 전이라 아직 없음 |
| `US500`, `IXIC`, `DJI` | Open High Low Close Volume Adj Close | 2026-12-07 | 미국 12-07 장 마감 뒤 |
| `USD/KRW` | Open High Low Close Volume(0) Adj Close | **2026-12-08** | UTC 날짜 봉, 00:00 UTC부터 진행 중 값이 들어옴 → `fx` 규칙 필요 |

쓰는 열은 Open High Low Close Volume만(S9a와 같음). `Change`·`Comp` 등은 버리고 우리가 계산.

## 1. 고정 목록 (D86) — `app/market.py`

| 코드(주소·파일) | FDR 심볼 | 이름 | 단위 | 마감 규칙 | 자릿수 |
|---|---|---|---|---|---|
| `KS11` | `KS11` | 코스피 | point | kr (16:00 KST) | 2 |
| `KQ11` | `KQ11` | 코스닥 | point | kr | 2 |
| `US500` | `US500` | S&P 500 | point | us (16:30 ET) | 2 |
| `IXIC` | `IXIC` | 나스닥 | point | us | 2 |
| `DJI` | `DJI` | 다우 | point | us | 2 |
| `USDKRW` | `USD/KRW` | 원/달러 환율 | KRW | **fx** | 2 |

- **fx 규칙**: UTC 날짜가 끝난 봉만. UTC 오늘 날짜 봉은 항상 버림. 신선 기준 = 가장 최근 00:00 UTC(= 09:00 KST). 화면 날짜가 그 봉 날짜라 사실 그대로.
- 캐시: `data/quotes/fdr/index/{코드}.json`, S9a `format: 2` 그대로. 스레드 풀(4개·10초)·종목별 Lock·실패 60초 대기 공유(D76).
- 외부 호출은 이 표의 `Instrument`로만. 주소의 코드는 표 조회 키로만 쓰고 FDR·파일 경로에 직접 안 넣음(`USD/KRW`의 `/`도 여기서 막힘).
- 거래량: 환율은 전부 0 → `null`(S9a 5절) → 막대·칸 숨김.

## 2. API (D86·D87)

```
GET /api/market                                          시장 칸 6개. 늘 200, 순서 = 위 표
200 {"items": [
  {"code": "KS11", "name": "코스피", "kind": "index", "unit": "point", "decimals": 2,
   "last": {"date": "2026-12-07", "close": 5223.94}, "prev": {"date": "2026-12-04", "close": 5241.55},
   "change": -17.61, "change_pct": -0.34,
   "spark": [["2026-11-07", 5100.12], ...]},             // 마지막 봉 − 1개월 이상 종가 (D73 기간 규칙)
  {"code": "DJI", "name": "다우", "kind": "index", "unit": "point", "decimals": 2, "error": "prices_unavailable"},
  ...
]}
  - 6개를 별도 풀(6개)에서 동시에 QuoteSource.daily → 전체 12초 기다림. 못 끝낸 칸은 error(받기는 배경에서 계속돼 다음엔 캐시)

GET /api/market/{code}?range=1y&interval=d               지수 화면. range·interval·422 조합은 S9a와 같음
200 {"index": null}                                        표에 없는 코드 → 외부 호출 0 (D11·D76)
200 {"index": {"code", "name", "kind", "unit", "decimals", "currency": null | "KRW",
               "last", "prev", "change", "change_pct", "w52", "chart", "days"}}   // S9a 공통 부분(chart.view) 그대로
503 {"detail": "prices_unavailable", "index": {"code", "name", "kind", "unit"}}     // 이름은 띄울 수 있게
```

- 종목 전용 키(`market`, `exchange`, `shares`, `market_cap`, `relation`)는 없음. 프론트는 같은 차트·표 부품을 쓰고 없는 칸만 숨김.
- 프론트 주소: `/stocks/index/{code}`(정적 경로라 `/stocks/:market/:code`보다 먼저 맞음). 표에 없으면 "찾을 수 없어요".

## 3. 홈 시장 한 줄 (D87, D41 보완)

| 안 | 판단 |
|---|---|
| `/api/home`에 `market` 키 | **버림**. 외부 호출(최대 12초)이 홈 전체를 기다리게 함. D41은 DB 읽기만 모은 것 |
| 프론트가 `/api/market` 따로 호출, 칸 셋(KS11, US500, USDKRW)만 | **채택**. 홈은 `/api/home`으로 먼저 그림. 시장 줄은 늦게 와도 되고, 실패·시간 초과(15초)면 줄만 숨김. `error` 칸은 그 칸만 숨김 |

D56(링크는 부가 정보라 따로 부르고 실패하면 숨김)과 같은 원칙. 홈 회귀: `/api/market`이 503·지연이어도 홈 나머지가 그대로(QA).

## 4. 가짜 모드 (D88 중 S9b 몫)

`fake_stocks.json`에 `"indices"` 추가. 날짜·공식은 S9a 9절 그대로(`end` 2026-12-04, 평일 1,320개). 자릿수 2.

| 코드 | base | step | phase | volume |
|---|---|---|---|---|
| KS11 | 2400 | 12.5 | 3 | 300,000,000 |
| KQ11 | 700 | 3.5 | 9 | 900,000,000 |
| US500 | 5000 | 25 | 25 | 3,000,000,000 |
| IXIC | 16000 | 80 | 22 | 5,000,000,000 |
| DJI | — | — | — | — (`quote` 없음 → 실패 칸 QA) |
| USDKRW | 1300 | 2.5 | 6 | 없음 → 거래량 null |

- phase는 개발이 확인해 조정 가능: 마지막 날 상승 칸·하락 칸이 각각 1개 이상(색 QA). 조정 값은 이 표에 반영.
- (개발 반영) US500 phase 17 → 25(마지막 날 상승 칸 둘: US500, IXIC). 미국 지수 3개는 `end` 2026-12-03(스펙 QA: 국내·미국 칸 날짜가 다르게). 이 공식은 전날 대비가 늘 ±step이라 0인 칸은 만들 수 없음.
- 가짜 모드에서 `/api/market/ZZZ` → null, fetch 0(D76 테스트).

## 5. 판단과 분리 (D72·D90)

- 지수·환율 값은 `runs`·제안·검증에 안 들어감. L5 지수 비교, L1 환율 반영은 각 단계에서 **백테스트 쪽 캐시(write-once)** 로 따로 정함 — 이 표시용 캐시를 재사용하지 않음.
- `market.py`는 S9a 10절 `DISPLAY` 목록에 포함. `FinanceDataReader` import 0(`prices.py`를 거침). `INSERT`·`UPDATE`·`DELETE` 0.
- 테스트: `/api/market` 응답에 `shares`·`market_cap` 키 0, 이름 붙은 종목 목록 0(D46·D89).
