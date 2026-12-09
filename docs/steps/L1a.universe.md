# L1a. 연도별 시가총액 상위 10 스냅샷 (2021~2024) — 초안

규칙은 `guardrails/universe.yaml`과 같음. 국내 = KOSPI 보통주(우선주·ETF·리츠 제외), 미국 = S&P 500 회사 단위(A·B·C주 합산, 대표 코드 1개). 기준 = 그해 첫 거래일 종가 시가총액.
`guardrails/`는 건드리지 않았다. 아래 yaml은 사람이 확인한 뒤 커밋할 초안.

## 1. 첫 거래일

| 연도 | 국내 (KOSPI) | 미국 (NYSE) | 확인 |
|---|---|---|---|
| 2021 | 2021-01-04 | 2021-01-04 | FDR 일봉 첫 행 (005930, AAPL) |
| 2022 | 2022-01-03 | 2022-01-03 | 〃 |
| 2023 | **2023-01-02** | **2023-01-03** | 〃 (미국 1/2 휴장, 날짜가 다름) |
| 2024 | 2024-01-02 | 2024-01-02 | 〃 |

2023은 두 시장 날짜가 달라서 `as_of`를 시장마다 두어야 한다. 로더의 `as_of == period.start` 검사 방식은 아키텍트가 결정해야 한다.

## 2. yaml 초안

```yaml
snapshots:
  "2021":
    kr:
      as_of: "2021-01-04"
      symbols:
        - {code: "005930", name: 삼성전자}
        - {code: "000660", name: SK하이닉스}
        - {code: "051910", name: LG화학}
        - {code: "207940", name: 삼성바이오로직스}
        - {code: "035420", name: NAVER}
        - {code: "068270", name: 셀트리온}
        - {code: "006400", name: 삼성SDI}
        - {code: "005380", name: 현대차}
        - {code: "035720", name: 카카오}
        - {code: "012330", name: 현대모비스}     # 경계: 11위 삼성물산과 0.9% 차
    us:
      as_of: "2021-01-04"
      symbols:
        - {code: "AAPL", name: Apple}
        - {code: "MSFT", name: Microsoft}
        - {code: "AMZN", name: Amazon}
        - {code: "GOOGL", name: Alphabet}
        - {code: "META", name: Meta Platforms}   # 당시 FB
        - {code: "TSLA", name: Tesla}
        - {code: "BRK-B", name: Berkshire Hathaway}
        - {code: "V", name: Visa}                # 경계: 주식 종류 기준(5절)
        - {code: "WMT", name: Walmart}
        - {code: "JNJ", name: Johnson & Johnson}
  "2022":
    kr:
      as_of: "2022-01-03"
      symbols:
        - {code: "005930", name: 삼성전자}
        - {code: "000660", name: SK하이닉스}
        - {code: "035420", name: NAVER}
        - {code: "207940", name: 삼성바이오로직스}
        - {code: "035720", name: 카카오}
        - {code: "005380", name: 현대차}
        - {code: "006400", name: 삼성SDI}
        - {code: "051910", name: LG화학}
        - {code: "000270", name: 기아}
        - {code: "323410", name: 카카오뱅크}     # 경계: 11위 셀트리온과 2.6% 차
    us:
      as_of: "2022-01-03"
      symbols:
        - {code: "AAPL", name: Apple}
        - {code: "MSFT", name: Microsoft}
        - {code: "GOOGL", name: Alphabet}
        - {code: "AMZN", name: Amazon}
        - {code: "TSLA", name: Tesla}
        - {code: "META", name: Meta Platforms}   # 당시 FB
        - {code: "NVDA", name: NVIDIA}
        - {code: "BRK-B", name: Berkshire Hathaway}
        - {code: "V", name: Visa}                # 경계: 주식 종류 기준
        - {code: "JPM", name: JPMorgan Chase}    # 경계: 11위 UNH와 1.0% 차
  "2023":
    kr:
      as_of: "2023-01-02"
      symbols:
        - {code: "005930", name: 삼성전자}
        - {code: "373220", name: LG에너지솔루션}
        - {code: "207940", name: 삼성바이오로직스}
        - {code: "000660", name: SK하이닉스}
        - {code: "051910", name: LG화학}
        - {code: "006400", name: 삼성SDI}
        - {code: "005380", name: 현대차}
        - {code: "035420", name: NAVER}
        - {code: "000270", name: 기아}
        - {code: "035720", name: 카카오}         # 경계: 11위 POSCO홀딩스와 2.0% 차
    us:
      as_of: "2023-01-03"
      symbols:
        - {code: "AAPL", name: Apple}
        - {code: "MSFT", name: Microsoft}
        - {code: "GOOGL", name: Alphabet}
        - {code: "AMZN", name: Amazon}
        - {code: "BRK-B", name: Berkshire Hathaway}
        - {code: "UNH", name: UnitedHealth Group}
        - {code: "JNJ", name: Johnson & Johnson}
        - {code: "V", name: Visa}                # 경계: 주식 종류 기준
        - {code: "XOM", name: Exxon Mobil}
        - {code: "JPM", name: JPMorgan Chase}    # 경계: 11위 WMT와 2.5% 차
  "2024":
    kr:
      as_of: "2024-01-02"
      symbols:
        - {code: "005930", name: 삼성전자}
        - {code: "000660", name: SK하이닉스}
        - {code: "373220", name: LG에너지솔루션}
        - {code: "207940", name: 삼성바이오로직스}
        - {code: "005380", name: 현대차}
        - {code: "005490", name: POSCO홀딩스}
        - {code: "000270", name: 기아}
        - {code: "035420", name: NAVER}
        - {code: "051910", name: LG화학}
        - {code: "068270", name: 셀트리온}       # 상장주식수 기준(합병 신주 미상장), 11위 삼성SDI와 5.5% 차
    us:
      as_of: "2024-01-02"
      symbols:
        - {code: "AAPL", name: Apple}
        - {code: "MSFT", name: Microsoft}
        - {code: "GOOGL", name: Alphabet}
        - {code: "AMZN", name: Amazon}
        - {code: "NVDA", name: NVIDIA}
        - {code: "META", name: Meta Platforms}
        - {code: "TSLA", name: Tesla}
        - {code: "BRK-B", name: Berkshire Hathaway}
        - {code: "LLY", name: Eli Lilly}
        - {code: "V", name: Visa}                # 경계: 주식 종류 기준, 11위 AVGO와 4.5% 차
```

## 3. 근거: 국내 (단위 조원, 종가 × 상장주식수)

출처
- **K1** 일자별 KOSPI 시가총액 순위 게시물(무색계 블로그). 열은 네이버 금융 시가총액 표와 같다(현재가·시가총액(억)·상장주식수(천주)). 장 마감 뒤 18:16에 게시됐다.
  [2022-01-03](https://msg.soledot.com/blog/fo/20088/blogview.sd) · [2023-01-02](https://msg.soledot.com/blog/fo/21695/blogview.sd) · [2024-01-02](https://msg.soledot.com/blog/fo/23384/blogview.sd) · [2021-12-15](https://msg.soledot.com/blog/fo/20044/blogview.sd)(2021 주식수 참고). 2차 출처라서 종가를 FDR·Yahoo 종가와 대조했다(삼성전자·SK하이닉스·현대차·기아·NAVER·LG화학·카카오·카카오뱅크·POSCO홀딩스 일치).
- **K2** 2021-01-04 순위표 원자료는 찾지 못했다. 그래서 실제 종가(Yahoo `auto_adjust=False`)와 K1 2021-12-15 상장주식수로 계산했다. 순위는 아래 기사 두 건으로 맞춰 봤다.
  [뉴스토마토](https://newstomato.com/ReadNews.aspx?no=1027563): 1/4 기준 우선주 포함 순위가 현대차 9위·카카오 10위(약 35조)·기아 13위·삼성전자우 4위·삼성바이오 5위·셀트리온 7위다.
  [뉴시스](https://www.newsis.com/view/NISX20201231_0001289941): 2020-12-30 KRX 기준이고, 삼성전자 483.552조·LG화학 58.168조·삼성SDI 43.184조가 계산값과 맞는다.

| 순위 | 2021-01-04 (K2) | 2022-01-03 (K1) | 2023-01-02 (K1) | 2024-01-02 (K1) |
|---|---|---|---|---|
| 1 | 삼성전자 495.5 | 삼성전자 469.2 | 삼성전자 331.3 | 삼성전자 475.2 |
| 2 | SK하이닉스 91.7 | SK하이닉스 93.5 | LG에너지솔루션 104.4 | SK하이닉스 103.7 |
| 3 | LG화학 62.8 | NAVER 61.7 | 삼성바이오로직스 58.9 | LG에너지솔루션 100.5 |
| 4 | 삼성바이오로직스 (기사 순위) | 삼성바이오로직스 60.3 | SK하이닉스 55.1 | 삼성바이오로직스 56.2 |
| 5 | NAVER 48.1 | 카카오 51.0 | LG화학 42.6 | 현대차 42.4 |
| 6 | 셀트리온 (기사 순위, 46.1~48.1 사이) | 현대차 45.0 | 삼성SDI 41.4 | POSCO홀딩스 41.3 |
| 7 | 삼성SDI 46.1 | 삼성SDI 44.7 | 현대차 33.5 | 기아 39.2 |
| 8 | 현대차 44.3 | LG화학 43.6 | NAVER 29.4 | NAVER 36.9 |
| 9 | 카카오 약 35 (기사) | 기아 33.5 | 기아 24.9 | LG화학 34.8 |
| 10 | 현대모비스 ≥27.1 | 카카오뱅크 28.1 | 카카오 23.5 | 셀트리온 33.9 |
| 11 | 삼성물산 26.9 | 셀트리온 27.4 | POSCO홀딩스 23.0 | 삼성SDI 32.1 |
| 12 | 기아 25.9 | POSCO 24.4 | 셀트리온 22.5 | 포스코퓨처엠 27.3 |
| 10↔11 차 | **0.9%** | 2.6% | 2.0% | 5.5% |

- 빠진 것: 삼성전자우(우선주)는 매년 5위 안팎이라 뺐다. LG에너지솔루션은 2022-01-27 상장이라 2022 스냅샷에 없다. ETF·리츠는 상위권에 없다.
- 2021 현대모비스 값은 2021-12 상장주식수 94,573천 주로 계산했다. 2021년 중 주식 수는 소각으로 줄기만 했으므로 1/4 실제 값은 이보다 크거나 같다. 삼성물산 주식 수(186,887천)가 2021년 중 변하지 않았다는 건 가정이다.
- 2024 셀트리온은 KRX 상장주식수(146,403천) 기준이다. 셀트리온헬스케어 합병 신주(2024-01-12 상장)를 넣으면 더 커지므로 어느 쪽이든 10위 안이다.

## 4. 근거: 미국 (단위 10억 달러, 종가 × 주식수)

출처
- 종가는 Yahoo Finance 일봉(`auto_adjust=False`)에 이후 분할 배수를 되돌린 실제 종가다(예: [AAPL history](https://finance.yahoo.com/quote/AAPL/history)).
- 주식수: 경계 종목은 SEC 10-K·10-Q 표지의 `dei:EntityCommonStockSharesOutstanding`에서 가져와 as_of 앞뒤 값을 썼다.
  [JPM](https://data.sec.gov/api/xbrl/companyconcept/CIK0000019617/dei/EntityCommonStockSharesOutstanding.json) · [UNH](https://data.sec.gov/api/xbrl/companyconcept/CIK0000731766/dei/EntityCommonStockSharesOutstanding.json) · [JNJ](https://data.sec.gov/api/xbrl/companyconcept/CIK0000200406/dei/EntityCommonStockSharesOutstanding.json) · [WMT](https://data.sec.gov/api/xbrl/companyconcept/CIK0000104169/dei/EntityCommonStockSharesOutstanding.json) · [XOM](https://data.sec.gov/api/xbrl/companyconcept/CIK0000034088/dei/EntityCommonStockSharesOutstanding.json) · [AVGO](https://data.sec.gov/api/xbrl/companyconcept/CIK0001730168/dei/EntityCommonStockSharesOutstanding.json) · [LLY](https://data.sec.gov/api/xbrl/companyconcept/CIK0000059478/dei/EntityCommonStockSharesOutstanding.json)
- Visa 클래스별 주식수는 10-Q 표지에서 가져왔다. [2021-01-22](https://www.sec.gov/Archives/edgar/data/1403161/000140316121000012/v-20201231.htm) · [2022-01-19](https://www.sec.gov/Archives/edgar/data/1403161/000140316122000013/v-20211231.htm) · [2023-01-18](https://www.sec.gov/Archives/edgar/data/1403161/000140316123000013/v-20221231.htm) · [2024-01-17](https://www.sec.gov/Archives/edgar/data/1403161/000140316124000016/v-20231231.htm)
- 상위권(AAPL·MSFT·AMZN·GOOGL·META·TSLA·NVDA·BRK)은 Yahoo 주식수 시계열(yfinance `get_shares_full`)을 썼다. 경계에서 멀어 순위에 영향이 없다. Alphabet은 A+B+C, Berkshire는 A주 환산, Visa는 B·C 전환 합산(Yahoo)이다.

| 순위 | 2021-01-04 | 2022-01-03 | 2023-01-03 | 2024-01-02 |
|---|---|---|---|---|
| 1 | AAPL 2,200 | AAPL 2,986 | AAPL 1,990 | AAPL 2,887 |
| 2 | MSFT 1,646 | MSFT ~2,540 | MSFT 1,786 | MSFT 2,756 |
| 3 | AMZN 1,599 | GOOGL ~1,925 | GOOGL ~1,157 | GOOGL ~1,737 |
| 4 | GOOGL ~1,168 | AMZN 1,728 | AMZN 876 | AMZN 1,549 |
| 5 | META ≥728 | TSLA 1,205 | BRK 684 | NVDA 1,190 |
| 6 | TSLA 692 | META ≥916 | UNH 484 | META 890 |
| 7 | BRK 537 | NVDA 751 | JNJ 465 | TSLA 790 |
| 8 | V 480 | BRK 674 | V 439 | BRK 789 |
| 9 | WMT 415 | V 481 | XOM 434~439 | LLY 562 |
| 10 | JNJ 412 | JPM 477.5 | JPM 396~398 | V 532 |
| 11 | JPM 384 | UNH 472.6 | WMT 387 | AVGO 508 |
| 12 | MA 350 | JNJ 452 | PG 359 | UNH 499 |
| 10↔11 차 | 7% | **1.0%** | 2.5% | 4.5% |

- S&P 500 편입: TSLA는 2020-12-21 편입이라 2021에 포함된다. 그 밖의 종목은 기간 내내 구성 종목이었다.
- META의 2021·2022 값은 2022-06 주식수(27.06억 주)를 썼다. 자사주 매입으로 주식 수가 줄기만 했으므로 실제 값은 이보다 크거나 같고, 순위는 같다.

## 5. 경계 — 출처·기준에 따라 바뀌는 곳

| 연도·시장 | 지금 10위 | 대안 | 이유 |
|---|---|---|---|
| 2021 kr | 현대모비스 | 삼성물산 | 0.9% 차. 그날 원자료가 없어 계산값 |
| 2022 kr | 카카오뱅크 | 셀트리온 | 2.6% 차 |
| 2023 kr | 카카오 | POSCO홀딩스 | 2.0% 차 |
| 2022 us | JPM | UNH | 1.0% 차 |
| **매년 us** | V | 2021 JPM · 2022 UNH · 2023 WMT · 2024 AVGO | Visa를 **A주만** 세면 369·367·337·409(10억 달러)로 10위 밖. 회사 단위(B·C 전환 포함)면 10위 안 |

참고: 이미 있는 2025 목록도 경계가 가깝다. LLY 738 대 WMT 723(10억 달러, 2.1% 차, SEC 주식수 기준)이고 지금 목록과 같은 결론이다. 2025 V(Yahoo 전환 합산 609)는 어느 기준이든 10위 밖이다.

## 6. FDR 일봉(시가·종가) 확인

80개(4년 × 2시장 × 10) 모두 해당 연도 일봉을 받았다. 상장폐지되거나 코드가 바뀐 종목은 목록에 없다(META는 FB 시절 일봉도 `META`로 나온다).

| 항목 | 내용 | 로더에 필요한 처리 |
|---|---|---|
| 카카오 2021-04-12~14 | Open·High·Low = 0, 거래량 0 (액면분할 거래정지) | 시가 0인 날 = 거래 없음 |
| 국내 FDR 가격 = 네이버 수정주가 | 삼성바이오·셀트리온·삼성SDI는 실제 종가와 다르다(예: 삼성바이오 2022-01-03 FDR 1,314,867 / 실제 911,000) | 수익률엔 문제 없음. 정수 주 수량은 실제와 달라질 수 있음 |
| 미국 FDR(Yahoo) 구간 | 끝날이 빠진다(2021-12-31·2024-12-31 누락). 시작 앞날이 끼기도 한다(2021 요청에 2020-12-31) | end + 1일로 요청하고 날짜로 잘라 쓰기 |

## 7. 확인 못 한 것

- KRX 원자료: pykrx `get_market_cap`은 KRX 로그인을 요구해 실패했다(`KRX_ID/KRX_PW` 없음, 응답 빈 JSON). 사람이 KRX 정보데이터시스템에서 4개 날짜 KOSPI 순위를 한 번 대조하는 것을 권한다.
- 2021-01-04 국내: 그날 순위표 원자료를 찾지 못했다. 삼성바이오로직스·셀트리온 실제 종가와 카카오의 그날 주식수는 확인하지 못했다(순위는 기사로 맞춤).
- 미국: 그날 날짜가 박힌 공개 순위표는 찾지 못했고, 종가 × 공시 주식수로 계산했다.
