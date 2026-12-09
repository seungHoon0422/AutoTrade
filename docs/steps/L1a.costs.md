# L1a 공식 제도 비용 조사

확인일: 2026-12-09 (모든 출처 공통). 단위 bp = 0.01%. 행 = 적용 시작일, 다음 행 전날까지 유효.
`guardrails/costs.yaml`에 옮길 후보값. 커밋은 사람이 한다 (L1.analysis 3절·9절).

---

## 1. 국내 증권거래세 + 농어촌특별세 (매도 시, 양도가액 기준)

| 적용 시작일 | KOSPI 거래세 | KOSPI 농특세 | **KOSPI 합계** | **KOSDAQ** (농특세 없음) | 근거 |
|---|---|---|---|---|---|
| 2021-01-01 | 8 | 15 | **23 bp** | **23 bp** | 시행령 제5조, 대통령령 제31290호(2020.12.29) |
| 2023-01-01 | 5 | 15 | **20 bp** | **20 bp** | 시행령 제5조, 대통령령 제33209호(2022.12.31) |
| 2024-01-01 | 3 | 15 | **18 bp** | **18 bp** | 같음 (제33209호 단계 일정) |
| 2025-01-01 | 0 | 15 | **15 bp** | **15 bp** | 같음 (본칙 KOSPI 영, KOSDAQ 1만분의 15) |
| 2026-01-01 | 5 | 15 | **20 bp** | **20 bp** | 시행령 제5조, 대통령령 제36001호(2025.12.31) — **2026에 다시 인상 확인** |

- 2026 개정 부칙 제2조: "제5조의 개정규정은 이 영 시행 이후 주권을 양도하는 경우부터 적용" → 2025-12-31 이전 체결분은 15bp.
- 농특세 15bp: 농어촌특별세법 제5조①5호(유가증권시장 양도가액 × 1만분의 15). 대상 시장은 같은 법 시행령 제5조①이 유가증권시장으로 한정 → KOSDAQ 없음. KOSPI 거래세가 0%여도(2025) 농특세는 부과(같은 법 제4조7호 단서).
- 2026 이후 추가 개정: 2026-12-09 기준 현행 시행령(시행 2026-01-02) 제5조 = KOSPI 1만분의 5, KOSDAQ 1만분의 20. 이후 변경 없음.
- 교차 확인: 토스증권 공지(2026-05-28)도 "코스피 0.05%+0.15%=0.2%, 코스닥 0.2%" — 법령과 일치.

출처
- 현행 시행령(제5조, 부칙 제36001호): https://www.law.go.kr/법령/증권거래세법시행령 (lsiSeq=280901)
- 2023-01-01 시행본(제33209호, 2023~2025 단계 일정 본문): https://www.law.go.kr/법령/증권거래세법시행령/(33209,20221231) (lsiSeq=247529)
- 2021-01-01 시행본(제31290호, 2021~2022 8bp·23bp): https://www.law.go.kr/법령/증권거래세법시행령/(31290,20201229) (lsiSeq=225167)
- 농어촌특별세법 제5조·제4조: https://www.law.go.kr/법령/농어촌특별세법
- 농어촌특별세법 시행령 제5조①: https://www.law.go.kr/법령/농어촌특별세법시행령
- 입법예고(2025.12.1~12.15): https://opinion.lawmaking.go.kr/gcom/ogLmPp/84572
- 기재부 보도자료 원문: **미확인** (검색에서 원문 못 찾음, 언론 보도만 확인: https://www.taxtimes.co.kr/mobile/article.html?no=272624)

---

## 2. 미국 SEC Section 31 fee (매도 시, 단위: 매도대금 100만 달러당 달러)

| 적용 시작일 | 요율 ($/백만) | bp 환산 | 회계연도 | 출처 |
|---|---|---|---|---|
| 2021-01-01 (2020-02-18부터 유지) | 22.10 | 0.221 | FY2020 | SEC PR 2020-7 |
| 2021-02-25 | 5.10 | 0.051 | FY2021 | SEC PR 2021-8 |
| 2022-05-14 | 22.90 | 0.229 | FY2022 | SEC PR 2022-60 |
| 2023-02-27 | 8.00 | 0.080 | FY2023 | SEC PR 2023-15 |
| 2024-05-22 | 27.80 | 0.278 | FY2024 | SEC Advisory 2024-2 |
| 2025-05-14 | 0.00 | 0 | FY2025 | SEC Advisory 2025-2 |
| 2026-04-04 | 20.60 | 0.206 | FY2026 | SEC Advisory 2026-2 |

- 회계연도가 바뀌어도(10-01) 새 고시 전까지 이전 요율 유지 (각 고시의 "until Sept 30 or 60 days after appropriation, whichever is later"). 2021-36·2023-41 고시가 이 유지를 재확인.
- FY2027 Section 31 고시: 2026-12-09 기준 **없음** (고시 목록에 FY2027은 6(b) 등록수수료만) → 20.60 유지로 보임.
- SEC 기준일은 "charge date", FINRA 안내(2026-03-17)는 "trade date 2026-04-04 이후". **차이 표시**: 토스증권은 "2026-04-02 오전 9시 데이마켓 체결분부터" 0.00206% 적용(최소 $0.01, 소수 셋째 자리 반올림). 백테스트는 SEC 날짜를 쓰고, 토스 기준은 메모로.

출처
- 고시 목록: https://www.sec.gov/rules-regulations/fee-rate-advisories
- https://www.sec.gov/news/press-release/2020-7 · https://www.sec.gov/news/press-release/2021-8 · https://www.sec.gov/news/press-release/2021-36
- https://www.sec.gov/news/press-release/2022-60 · https://www.sec.gov/newsroom/press-releases/2023-15 · https://www.sec.gov/newsroom/press-releases/2023-41
- https://www.sec.gov/rules-regulations/fee-rate-advisories/2024-2 · https://www.sec.gov/rules-regulations/fee-rate-advisories/2025-2 · https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2
- FINRA Information Notice 2026-03-17: https://www.finra.org/rules-guidance/notices/information-notice-20260317

---

## 3. 미국 FINRA TAF (매도 시, covered equity securities)

| 적용 시작일 | 주당 ($) | 거래당 상한 ($) | 출처 |
|---|---|---|---|
| 2021-01-01 (2020부터 유지) | 0.000119 | 5.95 | SR-FINRA-2020-032 표 "2021 (no change)" |
| 2022-01-01 | 0.000130 | 6.49 | SR-FINRA-2020-032 |
| 2023-01-01 | 0.000145 | 7.27 | SR-FINRA-2020-032 |
| 2024-01-01 | 0.000166 | 8.30 | SR-FINRA-2020-032 / 규칙집 2024-01-01~2025-12-31 판 |
| 2026-01-01 | 0.000195 | 9.79 | SR-FINRA-2024-019 (2025는 변동 없음) |
| **2026-10-01** | **0** | **0** | SR-FINRA-2026-021 — 3개월 부과 중단(~2026-12-31), 즉시 효력 |
| 2027-01-01 | 0.000195 | 9.79 | 재개. SR-FINRA-2026-020: 2027~2028은 2026 요율 유지 |

- SR-FINRA-2024-019 원래 일정의 2029 이후 인상은 SR-FINRA-2026-020으로 2년씩 미뤄짐(2031~). 백테스트 범위 밖.
- 규칙집 버전 구간(2024-01-01~2025-12-31 / 2026-01-01~09-30 / 2026-10-01~12-31 / 2027-01-01~2028-12-31)이 위 행과 일치.
- 토스증권 수수료 안내에는 **TAF 항목이 없음** → 토스가 고객에게 TAF를 넘기는지 **미확인**.

출처
- FR 고시(SR-FINRA-2020-032, 85 FR 66592, 연도별 표): https://www.govinfo.gov/content/pkg/FR-2020-10-20/pdf/2020-23141.pdf
- SR-FINRA-2024-019 요율 일정: https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule
- 규칙집 Schedule A Section 1: https://www.finra.org/rules-guidance/rulebooks/corporate-organization/section-1-member-regulatory-fees
- TAF 중단: https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-021.pdf (91 FR 60435, 페이지 https://www.finra.org/rules-guidance/rule-filings/sr-finra-2026-021)
- 일정 연기: https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-020.pdf

---

## 4. 참고값 — 토스증권 공개 수수료 (사용자 계좌 조건으로 최종 입력)

| 항목 | 적용 시작일 / 기간 | 값 | 출처 |
|---|---|---|---|
| 국내 매매 수수료 (KRX: 유가·코스닥) | 현행 기본 | 1.5 bp (매수·매도 각각, 1원 미만 절사) | 수수료 안내 |
| 국내 매매 수수료 (NXT) | 현행 기본 | 1.4 bp | 수수료 안내 |
| 국내 수수료 무료 이벤트 | 2025-12-15 ~ 2026-06-30 | 0 bp | 공지 2026-05-28 |
| 국내 기본 요율의 2021~2025 이력 | — | **미확인** | — |
| 미국 매매 수수료 | 이벤트 "2025-12-31까지 0.10%" → 현행 기본 0.1% | 10 bp | 공지 2024-08-05, 수수료 안내 |
| 미국 소액 무료 | — | 주문건 체결금액 $10 이하 무료(수수료 안내) / $10 미만(2024 공지) — **문구 차이** | 같음 |
| 미국 이벤트 이전 기본 요율·2021~2023 이력 | — | **미확인** | — |
| 환전 (정규 09:00~15:30, 국내 영업일) | 현행 | 매매기준율 대비 스프레드 1%의 95% 할인 = 5 bp | 수수료 안내 |
| 환전 (정규 외·주말·공휴일, 자동환전 포함) | 2026-04-22부터 | 50% 할인 = 50 bp | 수수료 안내 |
| 환전 2026-04-22 이전 조건 | — | **미확인** (무엇이 바뀌었는지 공지 원문 못 찾음) | — |
| 협의수수료 | 신청·승인, 6개월 | 국내 무료 / 해외 0.08% 또는 0.07% 이상 (자산·거래액 조건) | 수수료 안내 |
| 주식모으기 매수 | 2024-08-12부터 | 무료 (한도: 1천주·국내 1억원·해외 10만달러) | 검색 결과 요약(공지 id=9122 원문 미열람) |

출처
- 수수료 및 증거금: https://corp.tossinvest.com/ko/business?tab=commission
- 국내 무료 이벤트 종료 공지: https://corp.tossinvest.com/ko/post?type=notice&id=21854&category=52
- 해외 이벤트 수수료 연장 공지: https://corp.tossinvest.com/ko/post?category=52&id=9008&type=notice
- 주식모으기 무료 공지: https://corp.tossinvest.com/ko/post?category=52&id=9122&type=notice

---

## costs.yaml 반영 메모 (값만, 결정은 사람)

```yaml
kr:
  sell_tax_bps:
    - {from: "2021-01-01", KOSPI: 23, KOSDAQ: 23}
    - {from: "2023-01-01", KOSPI: 20, KOSDAQ: 20}
    - {from: "2024-01-01", KOSPI: 18, KOSDAQ: 18}
    - {from: "2025-01-01", KOSPI: 15, KOSDAQ: 15}
    - {from: "2026-01-01", KOSPI: 20, KOSDAQ: 20}
us:
  sec_fee_per_million_usd:
    - {from: "2021-01-01", rate: 22.10}
    - {from: "2021-02-25", rate: 5.10}
    - {from: "2022-05-14", rate: 22.90}
    - {from: "2023-02-27", rate: 8.00}
    - {from: "2024-05-22", rate: 27.80}
    - {from: "2025-05-14", rate: 0.00}
    - {from: "2026-04-04", rate: 20.60}
  taf_per_share_usd:
    - {from: "2021-01-01", rate: 0.000119, cap: 5.95}
    - {from: "2022-01-01", rate: 0.000130, cap: 6.49}
    - {from: "2023-01-01", rate: 0.000145, cap: 7.27}
    - {from: "2024-01-01", rate: 0.000166, cap: 8.30}
    - {from: "2026-01-01", rate: 0.000195, cap: 9.79}
    - {from: "2026-10-01", rate: 0, cap: 0}
    - {from: "2027-01-01", rate: 0.000195, cap: 9.79}
```
