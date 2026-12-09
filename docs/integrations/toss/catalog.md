
### GET /api/v1/orderbook — 호가 조회
매수/매도 호가 및 잔량을 조회합니다.  **Rate Limits Group**: `MARKET_DATA`
params: 
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `timestamp` ['string', 'null'] 데이터 시각. 데이터 미제공 시 null
  - `currency` obj 
  - `asks` array 매도호가 목록 (낮은 가격순)
    - `price` string 호가
    - `volume` string 잔량
  - `bids` array 매수호가 목록 (높은 가격순)
    - `price` string 호가
    - `volume` string 잔량

### GET /api/v1/prices — 현재가 조회
종목의 현재가 정보를 조회합니다. 최대 200건 까지 다건 조회를 지원하며 콤마(`,`)로 구분합니다.  **Rate Limits Group**: `MARKET_DATA`
params: symbols*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` array 
  - `symbol` string 종목 심볼
  - `timestamp` ['string', 'null'] 데이터 시각. 체결 미발생 등으로 시각이 없을 경우 null
  - `lastPrice` string 현재가
  - `currency` obj 

### GET /api/v1/trades — 최근 체결 내역 조회
당일 최근 체결 내역을 조회합니다.  **Rate Limits Group**: `MARKET_DATA`
params: count
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` array 
  - `price` string 체결가
  - `volume` string 체결 수량
  - `timestamp` string 체결 시각
  - `currency` obj 

### GET /api/v1/price-limits — 상/하한가 조회
종목의 당일 상한가 및 하한가를 조회합니다.  **Rate Limits Group**: `MARKET_DATA`
params: 
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `timestamp` string 데이터 시각
  - `upperLimitPrice` ['string', 'null'] 상한가. 미국 주식 등 가격제한이 없는 시장에서는 null
  - `lowerLimitPrice` ['string', 'null'] 하한가. 미국 주식 등 가격제한이 없는 시장에서는 null
  - `currency` obj 

### GET /api/v1/candles — 캔들 차트 조회
종목의 캔들(OHLCV) 차트 데이터를 조회합니다. 최대 200개 봉을 반환합니다.  봉은 최신순(`timestamp` 내림차순)으로 정렬됩니다 — 배열의 첫 요소가 가장 최근 봉, 마지막 요소가 가장 오래된 봉입니다.  **Rate Limits Group**: `MARKET_DATA_CHART`
params: interval*, count, before, adjusted
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `candles` array 캔들 목록. 최신순(`timestamp` 내림차순) 정렬 — 배열 첫 요소가 가장 최근 봉, 마지막 요소가 가장 오래된 봉입니
    - `timestamp` string 봉 기준 시각 - `1m`: 봉 종료 시각. 해당 봉은 `[timestamp - 1분, timestamp)` 구간의 체결을 집
    - `openPrice` string 시가
    - `highPrice` string 고가
    - `lowPrice` string 저가
    - `closePrice` string 종가
    - `volume` string 거래량
    - `currency` obj 
  - `nextBefore` ['string', 'null'] 다음 페이지 조회 시 `before` 쿼리 파라미터에 그대로 전달. 마지막 페이지면 null.

### GET /api/v1/stocks — 종목 기본 정보 조회
종목의 기본 정보를 조회합니다. `symbols` 를 콤마로 구분하여 최대 200건 까지 다건 조회를 지원합니다. 종목명, 시장, 통화, 상장 상태, 거래정지 여부 등 트레이딩에서 필요한 참조 데이터를 제공합니다.  **관련 API**: 마켓 전체 종목 목록(유니버스)이 필요하면 [`GET /api/v1/stocks/all`](#operation/listStocks) 을 사용하세요.  **Rate Limits Group**: `STOCK`
params: symbols*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` array 
  - `symbol` string 종목 심볼.
  - `name` string 종목명 (한글)
  - `englishName` string 영문 종목명
  - `isinCode` string 국제증권식별번호 (ISO 6166)
  - `market` string 상장 시장. warnings API의 exchange(거래소 단위)와 달리 시장 세그먼트 단위로 구분 enum=['KOSPI', 'KOSDAQ', 'NYSE', 'NASDAQ', 'AMEX', 'KR_ETC', 'US_ETC']
  - `securityType` string 종목 유형 enum=['STOCK', 'FOREIGN_STOCK', 'DEPOSITARY_RECEIPT', 'INFRASTRUCTURE_FUND', 'REIT', 'ETF', 'FOREIGN_ETF', 'ETN']
  - `isCommonShare` boolean 보통주 여부. 우선주인 경우 false
  - `status` string 상장 상태 enum=['SCHEDULED', 'ACTIVE', 'DELISTED']
  - `currency` obj 
  - `listDate` ['string', 'null'] 상장일 (YYYY-MM-DD, KST 기준). 정보 미제공 시 null
  - `delistDate` ['string', 'null'] 상장폐지일 (YYYY-MM-DD, KST 기준). 활성 종목은 null
  - `sharesOutstanding` string 발행주식수
  - `leverageFactor` ['string', 'null'] 레버리지 배수. ETF/ETN에만 적용 (1.0, 2.0, -1.0 등). 일반 주식 등 해당 없는 종목은 null
  - `koreanMarketDetail`  국내 시장 상세 정보. 국내 종목(KOSPI, KOSDAQ, KR_ETC)에만 제공되며, 해외 종목은 null

### GET /api/v1/stocks/all — 마켓별 전체 종목 조회
마켓(거래소)별 종목 리스트를 조회합니다. 종목 유니버스 구성 용도이며, 토스증권에서 거래 가능한 종목만 제공합니다. `status`·`securityType`·`commonShare` 로 유니버스를 필터링할 수 있습니다.  **정렬**: `symbol` 오름차순. 필터 조건에 해당하는 종목을 페이지네이션 없이 한 번에 반환합니다.  **응답 규모**: 마켓당 최대 수천 건(예: NASDAQ 약 2,800건, gzip 응답 약 30KB). 일 배치로 갱신되는 저변동 데이터이므로 하루 1회 조회 후 로컬 캐싱을 권장합니다.  **관련 API**: 여기서 얻은 `symbol` 로 [`GET /api/v1/stocks`](#operation/getStocks)(다건 상세 조회)를 호출해 종목명·통화·상장상태 등 
params: market*, status, securityType, commonShare
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` array 
  - `symbol` string 종목 심볼.
  - `name` string 종목명 (한글)
  - `securityType` string 종목 유형 enum=['STOCK', 'FOREIGN_STOCK', 'DEPOSITARY_RECEIPT', 'INFRASTRUCTURE_FUND', 'REIT', 'ETF', 'FOREIGN_ETF', 'ETN']
  - `isCommonShare` boolean 보통주 여부
  - `isinCode` string ISIN 코드

### GET /api/v1/stocks/{symbol}/warnings — 매수 유의사항 조회
종목의 매수 유의사항 및 변동성 완화(VI) 발동 정보를 조회합니다.  **포함 종류**: 정리매매(`LIQUIDATION_TRADING`), 단기과열종목(`OVERHEATED`), 투자경고(`INVESTMENT_WARNING`), 투자위험(`INVESTMENT_RISK`), VI 정적/동적/혼합(`VI_STATIC` / `VI_DYNAMIC` / `VI_STATIC_AND_DYNAMIC`), 신주인수권(`STOCK_WARRANTS`). 전체 enum 은 `StockWarning.warningType` 참조.  **"활성"의 시간 기준**: 응답 시점 기준으로 `startDate <= 오늘 <= endDate` 인 항목 (또는 `endDate` 가 `null` 인 진행 중 항목).  **응답 정렬**: `s
params: 
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` array 
  - `warningType` string 유의사항 유형. 클라이언트는 unknown code 를 허용하도록 구현해야 합니다.  | 값 | 의미 | |------|--- enum=['LIQUIDATION_TRADING', 'OVERHEATED', 'INVESTMENT_WARNING', 'INVESTMENT_RISK', 'VI_STATIC_AND_DYNAMIC', 'VI_STATIC', 'VI_DYNAMIC', 'STOCK_WARRANTS']
  - `exchange` ['string', 'null'] 거래소 코드 (KRX, NXT 등 물리적 거래소 단위). stocks API의 market(상장 시장 단위)과 추상화 수준이 
  - `startDate` ['string', 'null'] 적용 시작일 (inclusive, YYYY-MM-DD, KST 기준). 시작일 미정 시 null
  - `endDate` ['string', 'null'] 적용 종료일 (inclusive, YYYY-MM-DD, KST 기준). 진행 중이거나 미정 시 null

### GET /api/v1/stocks/{symbol}/investor-trading — 투자자별 매매동향 조회
국내(KR) 종목의 투자자별 매매동향을 일별 거래량 시계열로 조회합니다. 개인·외국인·기관·기타법인 4개 투자자 분류의 매수·매도·순매수 거래량을 최신순으로 제공하며, 기관은 7개 세부 분류(`breakdown`)를 함께 제공합니다. 외국인 보유 현황(`foreignerHolding`)과 CFD 잔고(`cfd`)도 일자별로 포함합니다.  - 국내(KR) 종목만 지원합니다. 다른 시장의 종목은 400 `unsupported-market` 으로 응답합니다. - 거래량은 KRX·NXT 통합 기준이며, 모든 수량은 주식 수(주) 정수입니다. 순매수(`netBuyVolume`)는   매수 − 매도로 계산되며 음수면 순매도입니다. 거래대금(금액) 축은 제공하지 않습니다. - `foreigner` 는 등록외국인 기준입니
params: count, until
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `nextUntil` ['string', 'null'] 다음 페이지 조회 기준일. 다음 페이지 조회 시 `until` 쿼리 파라미터에 그대로 전달. 더 이상 데이터가 없으면 null
  - `records` array 일별 투자자 매매동향 기록 목록 (최신순). 데이터가 없으면 빈 배열
    - `date` string 매매 기준일
    - `updatedAt` string 기록 전체의 마지막 갱신 시각 (투자자별 매매동향과 `foreignerHolding`·`cfd` 반영 포함). 당일 기록은 장
    - `individual`  개인. 당일 잠정 기록에는 개인 잠정치가 제공되지 않아 null 이며, 확정치가 반영되는 당일 저녁부터 값이 채워집니다
    - `foreigner`  등록외국인. 미등록 외국인은 포함하지 않으며, 시장 지표의 투자자별 매매대금 (`GET /api/v1/market-indica
      - `buyVolume` string 매수 거래량 (주, 정수)
      - `sellVolume` string 매도 거래량 (주, 정수)
      - `netBuyVolume` string 순매수 거래량 (주, 정수). 매수 거래량 − 매도 거래량, 음수면 순매도
    - `institution`  기관 합계
      - `buyVolume` string 기관 합계 매수 거래량 (주, 정수). `breakdown` 7개 항목의 `buyVolume` 합과 일치
      - `sellVolume` string 기관 합계 매도 거래량 (주, 정수). `breakdown` 7개 항목의 `sellVolume` 합과 일치
      - `netBuyVolume` string 기관 합계 순매수 거래량 (주, 정수). 매수 − 매도, 음수면 순매도. `breakdown` 7개 항목의 `netBuyVol
      - `breakdown`  기관 세부 7개 분류별 거래량. 당일 잠정 기록에는 제공되지 않아 null 이며, 확정치가 반영되는 당일 저녁부터 값이 채워집
    - `otherCorporation`  기타법인. 당일 잠정 기록에는 제공되지 않아 null 이며, 확정치가 반영되는 당일 저녁부터 값이 채워집니다
    - `foreignerHolding`  외국인 보유 현황. 해당 일자의 보유 데이터가 아직 반영되지 않았으면 null (당일 저녁 반영, 다음 영업일 오전 확정 갱신
    - `cfd`  CFD(차액결제거래) 잔고 현황. 해당 일자의 잔고 데이터가 아직 반영되지 않았으면 null (다음 영업일 새벽 반영, T+1

### GET /api/v1/stocks/{symbol}/program-trades — 프로그램매매 동향 조회
국내(KR) 종목의 프로그램매매 동향을 일별 거래량 시계열로 조회합니다. 차익거래(`arbitrage`)· 비차익거래(`nonArbitrage`) 각각의 매수·매도·순매수 거래량을 최신순으로 제공합니다.  - 국내(KR) 종목만 지원합니다. 다른 시장의 종목은 400 `unsupported-market` 으로 응답합니다. - KRX 시장 거래만 집계하며 NXT 거래는 포함하지 않습니다. 모든 수량은 주식 수(주) 정수입니다.   순매수(`netBuyVolume`)는 매수 − 매도로 계산되며 음수면 순매도입니다. 거래대금(금액) 축은 제공하지 않습니다. - 다음 페이지는 응답의 `nextUntil` 값을 `until` 파라미터로 전달해 조회합니다.  **데이터 적시성**: 당일 기록도 제공되며, 장 종료 전까
params: count, until
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `nextUntil` ['string', 'null'] 다음 페이지 조회 기준일. 다음 페이지 조회 시 `until` 쿼리 파라미터에 그대로 전달. 더 이상 데이터가 없으면 null
  - `records` array 일별 프로그램매매 기록 목록 (최신순). 데이터가 없으면 빈 배열
    - `date` string 매매 기준일
    - `arbitrage`  차익거래
      - `buyVolume` string 프로그램 매수 거래량 (주, 정수)
      - `sellVolume` string 프로그램 매도 거래량 (주, 정수)
      - `netBuyVolume` string 프로그램 순매수 거래량 (주, 정수). 매수 − 매도, 음수면 순매도
    - `nonArbitrage`  비차익거래
      - `buyVolume` string 프로그램 매수 거래량 (주, 정수)
      - `sellVolume` string 프로그램 매도 거래량 (주, 정수)
      - `netBuyVolume` string 프로그램 순매수 거래량 (주, 정수). 매수 − 매도, 음수면 순매도

### GET /api/v1/stocks/{symbol}/short-selling — 공매도 동향 조회
국내(KR) 종목의 공매도 동향을 일별 시계열로 조회합니다. 공매도 거래량·거래대금과 함께 해당 일자 전체 거래량·거래대금 대비 공매도 비중을 최신순으로 제공합니다.  - 국내(KR) 종목만 지원합니다. 다른 시장의 종목은 400 `unsupported-market` 으로 응답합니다. - 모든 금액은 원화(KRW)이며, 별도의 통화 필드는 제공하지 않습니다. - 비중(`shortSellingVolumeRate`·`shortSellingAmountRate`)의 분모는 정규장 외 세션   (장전·장후 시간외종가, 애프터마켓)을 포함한 해당 일자 누적 거래량·거래대금입니다.   분모 데이터가 없는 날짜는 비중이 null, 분모가 0 이면 `0` 입니다. - 다음 페이지는 응답의 `nextUntil` 값을 `unt
params: count, until
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `nextUntil` ['string', 'null'] 다음 페이지 조회 기준일. 다음 페이지 조회 시 `until` 쿼리 파라미터에 그대로 전달. 더 이상 데이터가 없으면 null
  - `records` array 일별 공매도 기록 목록 (최신순). 데이터가 없으면 빈 배열
    - `date` string 매매 기준일
    - `updatedAt` string 해당 기록의 마지막 갱신 시각
    - `shortSellingVolume` string 공매도 거래량 (주, 정수)
    - `shortSellingAmount` string 공매도 거래대금 (KRW, 정수)
    - `shortSellingVolumeRate` ['string', 'null'] 공매도 거래량 비중 (소수 비율, 소수 다섯째 자리까지). 해당 일자 전체 거래량 대비 공매도 거래량. 분모인 전체 거래량은 
    - `shortSellingAmountRate` ['string', 'null'] 공매도 거래대금 비중 (소수 비율, 소수 넷째 자리까지). 해당 일자 전체 거래대금 대비 공매도 거래대금. 분모인 전체 거래대

### GET /api/v1/stocks/{symbol}/credit-trades — 신용거래 동향 조회
국내(KR) 종목의 신용거래 동향을 일별 시계열로 조회합니다. 신용융자(`marginLoan`)·신용대주(`stockLoan`) 각각의 신규·상환·잔고 수량과 잔고 비율·공여율을 최신순으로 제공합니다.  - 국내(KR) 종목만 지원합니다. 다른 시장의 종목은 400 `unsupported-market` 으로 응답합니다. - 자기신용과 유통금융을 합산한 값이며, 모든 수량은 주식 수(주) 정수입니다. - `stockLoan`(신용대주)은 주식을 빌려 매도하는 개인 신용거래입니다. 기관 간 대차거래   (`GET /api/v1/stocks/{symbol}/securities-lending`)와는 다른 데이터입니다. - 해당 일자에 융자·대주 중 한쪽 데이터만 있으면 없는 쪽 객체는 null 입니다. - 다음 페
params: count, until
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `nextUntil` ['string', 'null'] 다음 페이지 조회 기준일. 다음 페이지 조회 시 `until` 쿼리 파라미터에 그대로 전달. 더 이상 데이터가 없으면 null
  - `records` array 일별 신용거래 기록 목록 (최신순). 데이터가 없으면 빈 배열
    - `date` string 매매 기준일
    - `updatedAt` string 해당 기록의 마지막 갱신 시각
    - `marginLoan`  신용융자 (돈을 빌려 매수하는 신용거래). 해당 일자의 융자 데이터가 없으면 null
    - `stockLoan`  신용대주 (주식을 빌려 매도하는 개인 신용거래). 기관 간 대차거래 (`GET /api/v1/stocks/{symbol}/se

### GET /api/v1/stocks/{symbol}/securities-lending — 대차거래 동향 조회
국내(KR) 종목의 대차거래 동향을 일별 시계열로 조회합니다. 대차 체결·상환·잔고 수량과 잔고 금액을 최신순으로 제공합니다.  - 국내(KR) 종목만 지원합니다. 다른 시장의 종목은 400 `unsupported-market` 으로 응답합니다. - 모든 금액은 원화(KRW)이며, 별도의 통화 필드는 제공하지 않습니다. - 대차거래는 기관 투자자 간 주식 대여·차입 거래입니다. 주식을 빌려 매도하는 개인 신용거래인   신용대주(`GET /api/v1/stocks/{symbol}/credit-trades` 의 `stockLoan`)와는 다른 데이터입니다. - 다음 페이지는 응답의 `nextUntil` 값을 `until` 파라미터로 전달해 조회합니다.  **데이터 적시성**: 일별 확정치는 해당 일자 저녁에 반
params: count, until
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `nextUntil` ['string', 'null'] 다음 페이지 조회 기준일. 다음 페이지 조회 시 `until` 쿼리 파라미터에 그대로 전달. 더 이상 데이터가 없으면 null
  - `records` array 일별 대차거래 기록 목록 (최신순). 데이터가 없으면 빈 배열
    - `date` string 매매 기준일
    - `updatedAt` string 해당 기록의 마지막 갱신 시각
    - `executionQuantity` string 대차 체결 수량 (주, 정수)
    - `repaymentQuantity` string 대차 상환 수량 (주, 정수)
    - `balanceQuantity` string 대차 잔고 수량 (주, 정수)
    - `balanceAmount` string 대차 잔고 금액 (KRW, 정수)

### GET /api/v1/exchange-rate — 환율 조회
KRW ↔ USD 환율 정보를 조회합니다.  - **갱신 주기 1분**, 참고용 표시 환율. 실제 주문 시 적용되는 거래 환율과 다를 수 있습니다. - `dateTime` 미지정 시 **현재 시점의 유효 환율**이 응답됩니다. - 응답의 `validFrom` ~ `validUntil` 은 해당 환율의 **유효 시간 윈도** (보통 1분) 입니다.  **Rate Limits Group**: `MARKET_INFO`
params: dateTime, baseCurrency*, quoteCurrency*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `baseCurrency` obj 기준 통화
  - `quoteCurrency` obj 표시 통화 (quote currency)
  - `rate` string 매수 환율 (1 baseCurrency = ? quoteCurrency)
  - `midRate` string 매매기준율 (은행간 mid rate)
  - `basisPoint` string 매매기준율(midRate) 대비 basis points. (rate - midRate) / midRate * 10000
  - `rateChangeType` string 등락 구분 enum=['UP', 'EQUAL', 'DOWN']
  - `validFrom` string 환율 유효 시작 시각
  - `validUntil` string 환율 유효 종료 시각

### GET /api/v1/market-calendar/KR — 국내 장 운영 정보 조회
국내 시장의 거래 가능 시간을 조회합니다. 통합 모드 (KRX+NXT) 기준이며, 장전/장후 시간외종가는 제외됩니다. 전일/당일/익일 3영업일 정보를 반환합니다. 모든 시간은 KST(+09:00) 기준.  **Rate Limits Group**: `MARKET_INFO`
params: date
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `today` obj 
    - `date` string 영업일 (KST 기준)
    - `integrated`  거래 가능 시간 (통합 모드 (KRX+NXT) 기준). 둘 다 휴장이면 null
  - `previousBusinessDay` obj 
    - `date` string 영업일 (KST 기준)
    - `integrated`  거래 가능 시간 (통합 모드 (KRX+NXT) 기준). 둘 다 휴장이면 null
  - `nextBusinessDay` obj 
    - `date` string 영업일 (KST 기준)
    - `integrated`  거래 가능 시간 (통합 모드 (KRX+NXT) 기준). 둘 다 휴장이면 null

### GET /api/v1/market-calendar/US — 해외 장 운영 정보 조회
미국 시장의 장 운영 시간을 조회합니다. 4 세션(`dayMarket`, `preMarket`, `regularMarket`, `afterMarket`) 별로 nullable. 휴장 시 4 세션 모두 null. 전일/당일/익일 3영업일 정보를 반환합니다. 모든 시간은 KST(+09:00) 기준.  **Rate Limits Group**: `MARKET_INFO`
params: date
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `today` obj 
    - `date` string 영업일 (미국 현지 기준)
    - `dayMarket`  데이마켓 세션 (토스증권). 휴장이면 null
    - `preMarket`  프리마켓 세션. 휴장이면 null
    - `regularMarket`  정규장 세션. 휴장이면 null
    - `afterMarket`  애프터마켓 세션. 휴장이면 null
  - `previousBusinessDay` obj 
    - `date` string 영업일 (미국 현지 기준)
    - `dayMarket`  데이마켓 세션 (토스증권). 휴장이면 null
    - `preMarket`  프리마켓 세션. 휴장이면 null
    - `regularMarket`  정규장 세션. 휴장이면 null
    - `afterMarket`  애프터마켓 세션. 휴장이면 null
  - `nextBusinessDay` obj 
    - `date` string 영업일 (미국 현지 기준)
    - `dayMarket`  데이마켓 세션 (토스증권). 휴장이면 null
    - `preMarket`  프리마켓 세션. 휴장이면 null
    - `regularMarket`  정규장 세션. 휴장이면 null
    - `afterMarket`  애프터마켓 세션. 휴장이면 null

### GET /api/v1/rankings — 주식 랭킹 조회
지정한 시장(`marketCountry`) · 기간(`duration`) · 기준(`type`)의 주식 랭킹을 조회합니다. 상위 100위까지 제공합니다.  - `TOP_GAINERS` / `TOP_LOSERS` 는 `duration=realtime` 을 지원하지 않습니다 (400 `unsupported-ranking-duration`). - `tradingVolume` / `tradingAmount` 의 집계 기준은 `type` 이 결정합니다 — `TOSS_SECURITIES_*` 는 토스증권 체결 기준, 그 외(`MARKET_*` / `TOP_*`)는 시장 전체 기준. - `price.basePrice` 는 `TOP_GAINERS` / `TOP_LOSERS` 만 `duration` 시작 시점 기준가이며, 
params: type*, marketCountry*, duration*, excludeInvestmentCaution, count
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `rankedAt` ['string', 'null'] 랭킹 집계 기준 시각. `rankings` 가 빈 배열이면 null
  - `rankings` array 랭킹 종목 목록 (순위 오름차순). 집계 데이터가 없으면 빈 배열. 항목 수는 `count` 이하일 수 있습니다.
    - `rank` integer 순위. 1부터 시작
    - `symbol` string 종목 심볼. KR: 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0101N0), US: 영문 티커 (예:
    - `currency` obj 
    - `price` obj 
      - `lastPrice` string 현재가
      - `basePrice` string 기준가. `TOP_GAINERS` / `TOP_LOSERS` 는 `duration` 시작 시점 기준가, 나머지 타입은 `dur
      - `changeRate` ['string', 'null'] 등락률, 소수비율 (`0.0125` = 1.25%). `(lastPrice - basePrice) / basePrice`. `
    - `tradingVolume` string 거래량 (`duration` 누적). 집계 기준은 `type` 이 결정합니다 — `TOSS_SECURITIES_*` 는 토스증
    - `tradingAmount` string 거래대금 (`duration` 누적). 집계 기준은 `tradingVolume` 과 동일합니다.

### GET /api/v1/rankings/investor-trading — 투자자별 순매수·순매도 랭킹 조회
국내(KR) 종목의 외국인·기관·개인 순매수 상위와 순매도 상위 종목을 한 번에 조회합니다. 투자자별로 순매수(`netBuyRankings`)·순매도(`netSellRankings`) 목록을 거래액 순으로 최대 100위까지 제공합니다.  - 대상은 국내(KR) 종목이며 ETF 를 포함합니다. 순매수·순매도 거래액은 KRX·NXT 통합 기준입니다. - 거래액은 원화(KRW) 정수이며 항상 양수입니다. `netBuyAmount` 는 매수 거래액에서 매도 거래액을, `netSellAmount` 는 매도 거래액에서 매수 거래액을 뺀 값입니다. - `count` 는 투자자별 순매수·순매도 목록에 각각 적용됩니다. 응답 항목 수는 `count` 보다 적을 수 있습니다. - 시세(현재가·등락률)는 포함하지 않습니다. 필
params: count
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `foreigner`  외국인
    - `rankedAt` ['string', 'null'] 해당 투자자 랭킹의 마지막 갱신 시각입니다. 투자자마다 갱신 시점이 달라 서로 다를 수 있습니다. 데이터를 제공할 수 없는 경
    - `netBuyRankings` array 순매수 상위 종목 (`netBuyAmount` 내림차순). 항목 수는 `count` 이하일 수 있습니다.
      - `rank` integer 순위. 1부터 시작
      - `symbol` string 종목 심볼. 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0167A0)
      - `currency` obj 
      - `netBuyAmount` string 순매수 거래액 (매수 − 매도). 원화(KRW) 정수, 항상 양수
    - `netSellRankings` array 순매도 상위 종목 (`netSellAmount` 내림차순). 항목 수는 `count` 이하일 수 있습니다.
      - `rank` integer 순위. 1부터 시작
      - `symbol` string 종목 심볼. 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0167A0)
      - `currency` obj 
      - `netSellAmount` string 순매도 거래액 (매도 − 매수). 원화(KRW) 정수, 항상 양수
  - `institution`  기관
    - `rankedAt` ['string', 'null'] 해당 투자자 랭킹의 마지막 갱신 시각입니다. 투자자마다 갱신 시점이 달라 서로 다를 수 있습니다. 데이터를 제공할 수 없는 경
    - `netBuyRankings` array 순매수 상위 종목 (`netBuyAmount` 내림차순). 항목 수는 `count` 이하일 수 있습니다.
      - `rank` integer 순위. 1부터 시작
      - `symbol` string 종목 심볼. 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0167A0)
      - `currency` obj 
      - `netBuyAmount` string 순매수 거래액 (매수 − 매도). 원화(KRW) 정수, 항상 양수
    - `netSellRankings` array 순매도 상위 종목 (`netSellAmount` 내림차순). 항목 수는 `count` 이하일 수 있습니다.
      - `rank` integer 순위. 1부터 시작
      - `symbol` string 종목 심볼. 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0167A0)
      - `currency` obj 
      - `netSellAmount` string 순매도 거래액 (매도 − 매수). 원화(KRW) 정수, 항상 양수
  - `individual`  개인
    - `rankedAt` ['string', 'null'] 해당 투자자 랭킹의 마지막 갱신 시각입니다. 투자자마다 갱신 시점이 달라 서로 다를 수 있습니다. 데이터를 제공할 수 없는 경
    - `netBuyRankings` array 순매수 상위 종목 (`netBuyAmount` 내림차순). 항목 수는 `count` 이하일 수 있습니다.
      - `rank` integer 순위. 1부터 시작
      - `symbol` string 종목 심볼. 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0167A0)
      - `currency` obj 
      - `netBuyAmount` string 순매수 거래액 (매수 − 매도). 원화(KRW) 정수, 항상 양수
    - `netSellRankings` array 순매도 상위 종목 (`netSellAmount` 내림차순). 항목 수는 `count` 이하일 수 있습니다.
      - `rank` integer 순위. 1부터 시작
      - `symbol` string 종목 심볼. 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0167A0)
      - `currency` obj 
      - `netSellAmount` string 순매도 거래액 (매도 − 매수). 원화(KRW) 정수, 항상 양수

### GET /api/v1/market-indicators/prices — 시장 지표 현재가 조회
시장 지표(국내 지수·국채)의 현재가를 조회합니다. 최대 200건 까지 다건 조회를 지원하며 콤마(`,`)로 구분합니다.  지원 심볼은 그룹 상단 **Market Indicators** 설명의 심볼 카탈로그(8종)를 따르며, 카탈로그에 없는 심볼은 400 `unsupported-symbol` 로 응답합니다.  **Rate Limits Group**: `MARKET_INDICATOR`
params: symbols*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` array 
  - `symbol` string 시장 지표 심볼. `GET /api/v1/market-indicators/prices` 의 심볼 카탈로그 참조
  - `timestamp` ['string', 'null'] 데이터 시각. 데이터 미제공 시 null
  - `lastPrice` string 현재가. 시장 호가 그대로이며, 통화·단위는 심볼 카탈로그를 따릅니다

### GET /api/v1/market-indicators/{symbol}/candles — 시장 지표 캔들 차트 조회
시장 지표(국내 지수·국채)의 캔들(OHLCV) 차트 데이터를 조회합니다. 최대 200개 봉을 반환합니다.  봉은 최신순(`timestamp` 내림차순)으로 정렬됩니다 — 배열의 첫 요소가 가장 최근 봉, 마지막 요소가 가장 오래된 봉입니다.  지원 심볼은 그룹 상단 **Market Indicators** 설명의 심볼 카탈로그(8종)와 동일하며, 카탈로그에 없는 심볼은 400 `unsupported-symbol` 로 응답합니다. 개별 종목의 캔들은 `GET /api/v1/candles` 를 사용하세요.  분봉(`1m`)은 지수(`KOSPI`·`KOSDAQ`)만 지원합니다. 국채(`KR_BOND_*`)는 일봉(`1d`)만 지원하며, 분봉 요청 시 400 `invalid-request` 로 응답합니다.  **R
params: symbol*, interval*, count, before
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `candles` array 캔들 목록. 최신순(`timestamp` 내림차순) 정렬 — 배열 첫 요소가 가장 최근 봉, 마지막 요소가 가장 오래된 봉입니
    - `timestamp` string 봉 시작 시각
    - `openPrice` string 시가
    - `highPrice` string 고가
    - `lowPrice` string 저가
    - `closePrice` string 종가
    - `volume` string 거래량
  - `nextBefore` ['string', 'null'] 다음 페이지 조회 시 `before` 쿼리 파라미터에 그대로 전달. 마지막 페이지면 null.

### GET /api/v1/market-indicators/{symbol}/investor-trading — 투자자별 매매대금 조회
KRX 시장(코스피·코스닥)의 투자자별 매매대금을 조회합니다. 개인·외국인·기관·기타법인 4개 투자자 분류의 매수·매도 거래대금을 집계 단위(`interval`)별 기록으로 최신순 제공하며, 기관은 7개 세부 분류(`breakdown`)를 함께 제공합니다.  - `KOSPI` / `KOSDAQ` 만 지원합니다. 그 외 심볼은 400 `unsupported-symbol` 로 응답합니다. - 모든 거래대금은 원화(KRW) 정수이며, 별도의 통화 필드는 제공하지 않습니다. - 4개 분류(개인·외국인·기관·기타법인)의 매수 합계와 매도 합계는 시장 전체 기준으로 서로 같습니다. - `foreigner` 는 외국인 전체 합계(등록·미등록 외국인 포함)이며, `institution` 의 `buyAmount`/`sell
params: symbol*, interval*, count, until
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `nextUntil` ['string', 'null'] 다음 페이지 조회 기준일. 다음 페이지 조회 시 `until` 쿼리 파라미터에 그대로 전달. 더 이상 데이터가 없으면 null
  - `records` array 집계 기간별 매매대금 기록 목록 (최신순). 데이터가 없으면 빈 배열
    - `date` string 집계 기준일. `interval` 이 나타내는 집계 기간의 대표 일자
    - `updatedAt` string 해당 기록의 마지막 갱신 시각. 당일 기록은 장 종료 전까지 갱신될 수 있으므로, 이 값으로 확정치·잠정치 여부를 판단할 수 
    - `individual`  개인
      - `buyAmount` string 매수 거래대금 (KRW, 정수)
      - `sellAmount` string 매도 거래대금 (KRW, 정수)
    - `foreigner`  외국인 합계 (등록·미등록 외국인 포함)
      - `buyAmount` string 매수 거래대금 (KRW, 정수)
      - `sellAmount` string 매도 거래대금 (KRW, 정수)
    - `institution`  기관 합계. `buyAmount`/`sellAmount` 는 `breakdown` 7개 항목의 합과 일치합니다
      - `buyAmount` string 기관 합계 매수 거래대금 (KRW, 정수). `breakdown` 7개 항목의 `buyAmount` 합과 일치
      - `sellAmount` string 기관 합계 매도 거래대금 (KRW, 정수). `breakdown` 7개 항목의 `sellAmount` 합과 일치
      - `breakdown` obj 
    - `otherCorporation`  기타법인
      - `buyAmount` string 매수 거래대금 (KRW, 정수)
      - `sellAmount` string 매도 거래대금 (KRW, 정수)

### GET /api/v1/sectors — 섹터 목록 조회
토스증권 섹터 분류 전체를 계층 정보와 함께 한 번에 반환합니다.  - 섹터는 토스증권 자체 산업 분류로, 한 종목이 여러 섹터에 속할 수 있습니다. - `depth` 0 = 대분류, 1 = 중분류, 2 = 소분류이며, `parentSectorId` 로 상위 섹터를 따라가면 전체 계층을 만들 수 있습니다. - 정렬은 `depth` 오름차순, 같은 depth 안에서는 `sectorId` 오름차순(숫자 기준)입니다. - 자주 바뀌지 않으므로 하루 한 번만 조회해 저장해 두고 쓰는 것을 권장합니다. 다른 섹터 API 의 `sectorId` 입력값은 이 목록에서 확인합니다.  **Rate Limits Group**: `SECTOR`
params: 
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `sectors` array 섹터 목록 (`depth` 오름차순, 같은 depth 안에서는 `sectorId` 오름차순)
    - `sectorId` string 섹터 식별자. 다른 섹터 API 의 경로 파라미터 `sectorId` 로 사용합니다.
    - `name` string 섹터명
    - `depth` integer 계층 깊이. 0 = 대분류, 1 = 중분류, 2 = 소분류
    - `parentSectorId` ['string', 'null'] 상위 섹터의 `sectorId`. 대분류(`depth` 0)는 null

### GET /api/v1/sectors/rankings — 섹터 랭킹 조회
지정한 시장(`marketCountry`) · 기간(`duration`) · 기준(`type`)의 섹터 랭킹을 조회합니다. 상위 100위까지 한 번에 제공합니다.  - 대상은 대분류(`depth` 0)와 중분류(`depth` 1) 섹터이며, 소분류(`depth` 2)는 포함되지 않습니다. - 소속 종목이 너무 적거나 해당 시장·기간의 데이터가 없는 섹터는 랭킹에 나타나지 않습니다. - `TOP_GAINERS` 는 `changeRate`, `MARKET_TRADING_AMOUNT` 는 `tradingAmount` 가 랭킹 기준값입니다. `tradingAmount` · `marketCapitalization` 은 데이터가 없으면 null 이고, `changeRate` 는 항상 값이 있습니다. - 금액은 US 도
params: type*, marketCountry*, duration*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `rankings` array 섹터 랭킹 목록 (순위 오름차순, 최대 100건). 데이터가 없으면 빈 배열.
    - `rank` integer 순위. 1부터 시작
    - `sectorId` string 섹터 식별자
    - `name` string 섹터명
    - `changeRate` ['string', 'null'] `duration` 기간 등락률, 소수비율 (`0.0179` = 1.79%). `TOP_GAINERS` 의 랭킹 기준값입니다.
    - `tradingAmount` ['string', 'null'] `duration` 누적 거래대금. `MARKET_TRADING_AMOUNT` 의 랭킹 기준값입니다. 통화는 `currency
    - `marketCapitalization` ['string', 'null'] 이 섹터에 속한 종목들의 시가총액 합계. 하위 섹터는 포함하지 않습니다. 통화는 `currency` 를 따르며 US 도 원화(
    - `currency` obj 

### GET /api/v1/sectors/{sectorId} — 섹터 상세 조회
섹터의 기본 정보(이름 · 계층 · 한 줄 요약)와 지정한 시장(`marketCountry`) 기준 기간별 등락률을 조회합니다.  - 기본 정보는 시장과 무관하며, `performance.changeRates` 만 `marketCountry` 기준입니다. - `changeRates` 는 `duration` 순서(`1d` → `1y`)로 항상 6건이며, 데이터가 없는 기간은 `changeRate` 가 null 입니다 (예: 해당 시장에 구성 종목이 없는 섹터). - 등락률은 소수비율입니다. - 목록(`GET /api/v1/sectors`)에 없는 `sectorId` 는 404 `sector-not-found` 로 응답합니다.  **Rate Limits Group**: `SECTOR`
params: sectorId*, marketCountry*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `sectorId` string 섹터 식별자
  - `name` string 섹터명
  - `depth` integer 계층 깊이. 0 = 대분류, 1 = 중분류, 2 = 소분류
  - `parentSectorId` ['string', 'null'] 상위 섹터의 `sectorId`. 대분류(`depth` 0)는 null
  - `summary` ['string', 'null'] 섹터 한 줄 요약. 등록되지 않은 섹터는 null
  - `performance` obj 
    - `changeRates` array 기간별 등락률. `duration` 순서(`1d` → `1y`)로 항상 6건
      - `duration` string 등락률 산정 기간. 모든 기간은 거래일 기준입니다. - `1d`: 1일 - `1w`: 1주 - `1mo`: 1개월 - `3mo enum=['1d', '1w', '1mo', '3mo', '6mo', '1y']
      - `changeRate` ['string', 'null'] 기간 등락률, 소수비율 (`0.0179` = 1.79%). 해당 기간의 데이터가 없으면 null 입니다. 

### GET /api/v1/sectors/{sectorId}/stocks — 섹터 구성 주식 조회
섹터(하위 섹터 포함)에 속한 보통주 전체를 지정한 시장(`marketCountry`) 기준으로 시가총액 내림차순 반환합니다.  - `volume` · `tradingAmount` 는 당일 누적값이며, 시세가 없는 종목은 null 입니다. - 금액은 US 종목도 원화(KRW) 환산값이며 통화는 각 항목의 `currency` 로 표기됩니다. - 상장폐지된 종목은 제외됩니다. - 목록(`GET /api/v1/sectors`)에 없는 `sectorId` 는 404 `sector-not-found` 로 응답합니다.  **Rate Limits Group**: `SECTOR`
params: sectorId*, marketCountry*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `stocks` array 구성 주식 목록 (시가총액 내림차순). 하위 섹터의 종목을 포함합니다. 해당 시장에 구성 주식이 없으면 빈 배열.
    - `symbol` string 종목 심볼. KR: 6자리 종목코드 (숫자 또는 영문·숫자 조합; 예: 005930, 0101N0), US: 영문 티커 (예:
    - `name` string 종목명
    - `volume` ['string', 'null'] 당일 누적 거래량 (주). 시세 데이터가 없으면 null
    - `tradingAmount` ['string', 'null'] 당일 누적 거래대금. 통화는 `currency` 를 따르며 US 종목도 원화(KRW) 환산값입니다. 시세 데이터가 없으면 nu
    - `marketCapitalization` ['string', 'null'] 시가총액 (매일 갱신). 통화는 `currency` 를 따르며 US 종목도 원화(KRW) 환산값입니다. 데이터가 없으면 nul
    - `currency` obj 

### GET /api/v1/sectors/{sectorId}/etfs — 섹터 관련 ETF 조회
이 섹터로 분류된 ETF 전체를 지정한 시장(`marketCountry`) 기준으로 반환합니다 (하위 섹터 미포함).  - 직전 분기 시가총액이 큰 순서이며, 시가총액 정보가 없는 ETF 는 뒤에 옵니다. - 심볼과 이름만 제공합니다. 시세는 `GET /api/v1/prices`, 종목 기본 정보는 `GET /api/v1/stocks` 를 사용하세요. - 상장폐지된 ETF 는 제외됩니다. - 목록(`GET /api/v1/sectors`)에 없는 `sectorId` 는 404 `sector-not-found` 로 응답합니다.  **Rate Limits Group**: `SECTOR`
params: sectorId*, marketCountry*
- `result`  성공 응답의 페이로드. 엔드포인트별 타입이 다르며, 각 엔드포인트 스펙에서 `allOf` 로 구체 타입을 명시합니다. 
- `result` obj 
  - `etfs` array 관련 ETF 목록 (직전 분기 시가총액이 큰 순서, 시가총액 정보가 없는 ETF 는 뒤). 해당 시장에 관련 ETF 가 없으면
    - `symbol` string ETF 심볼. KR: 6자리 종목코드 (예: 091160), US: 영문 티커 (예: SOXX)
    - `name` string ETF 명

## 첫 실제 호출 결과 (2026-12-08 22:17 KST, 미국 프리마켓 중)

| 확인 항목 | 결과 |
|---|---|
| 토큰 | 200, `token_type=Bearer`, `expires_in=86399` |
| 미국 클래스 주식 심볼 | **`.` 표기** (`BRK.B` 응답 있음, `BRK-B`는 결과에서 빠짐) → 우리 코드 `BRK-B` ↔ 토스 `BRK.B` 변환 필요 |
| 국내 1d 봉 `timestamp` | 그날 00:00 KST (`2026-12-08T00:00:00+09:00`) |
| 미국 1d 봉 `timestamp` | 미국 날짜 00:00 ET = 14:00 KST (`2026-12-08T14:00:00+09:00`) → 날짜는 ET 기준으로 읽기 |
| 오늘 봉 | 포함. 국내는 오늘 확정 봉, 미국은 프리마켓 진행 중 봉(거래량 13만) |
| `/prices` 프리·애프터 | 프리마켓 체결가를 줌(AAPL timestamp 22:17 KST) |
| 시장 지표 `timestamp` | `null` (KOSPI, KOSDAQ, 국채) |
| 순위 US | 동작. `tradingAmount`는 이름과 달리 원화 환산으로 보임(NVDA 2조) → 통화 확인 필요 |
| `/stocks` | 한글 이름(애플), 발행주식수, 시장, 상장일 정상 |

## S11 구현 중 확인한 것 (2026-12-08, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| 순위 US `tradingAmount` | `currency`가 USD여도 값은 **원화 환산**(거래대금 ÷ (현재가 × 거래량) ≈ 1300). → 응답 중앙값 비율 > 100이면 KRW로 판정(`amount_currency`), 표 열 머리는 `거래대금`(달러 표시 안 함) |
| 미국 장 운영(KST) | 데이마켓 10:00~18:00, 프리 18:00~23:30, 정규 23:30~06:00, 애프터 06:00~09:50 |
| 국내 장 운영(통합) | 08:00~20:00. 그 전은 "장 전"(`before`), 그 뒤 "장 마감" |
| 미국 분봉 거래일 | 데이마켓(전날 20:00 ET)부터 애프터(20:00 ET)까지 = (봉 끝 − 1분 + 4시간)의 ET 날짜 |
| 목록 수 | KOSPI 2,491(ETF 1,197), KOSDAQ 1,835, NYSE 2,286, NASDAQ 4,481, AMEX 4,067 |
| `/stocks` | `name` 한글, `englishName`, `leverageFactor` "2", `koreanMarketDetail.krxTradingSuspended` |
| 투자자별 매매 | `foreignerHolding.holdingRate`는 비율(0.4599) → ×100 소수 2자리 |
| 시장 지표 캔들 | 첫 화면에서 6칸 + 지금 값을 같이 부르면 `MARKET_INDICATOR_CHART` 429가 한 번 났음(캐시가 빈 첫 호출). 다음 호출부터 파일 캐시라 재현 안 됨 |

## S12b 첫 실호출 (2026-12-09 11:19~11:21 KST, 국내 장 중·미국 데이마켓, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| `/rankings` `rankedAt` 갱신 간격 | 국내 약 15초(11:19:26 → :41 → :56), 미국 약 20~30초 |
| 같은 `rankedAt`인데 값이 다름 | 있음(국내 000660 1,240,000 → 1,241,000, 미국 NVDA 129.80 → 129.81, `rankedAt` 그대로). 순위 계산 시각과 값 시각이 다를 수 있음 → 표 기준 시각은 응답 `rankedAt` 그대로(지어내지 않음) |
| 표 갱신 (우리 서버) | 프론트 15초, 서버 TTL 장 열림 10초 → 한 시장·정렬당 `RANKING` 15초에 1번(브라우저 네트워크: 0·15·30초) |
| 화면 = 원 응답 | 미국 거래대금 탭 상위 10행 현재가·등락률·거래량 = 같은 시각 `/api/board` 응답 |

## S12c 첫 실호출 (2026-12-09 11:27~11:29 KST, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| `/live?tail=` (우리 서버) | AAPL·005930 모두 tail 봉부터 꼬리(AAPL 11:20 → 7봉, 체결 없는 분은 봉 없음 / 005930 11:20 → 9봉). 꼬리 마지막 봉 = 같은 시각 `range=1d` 응답 마지막 봉. 추가 외부 호출 없음(분봉 캐시 이어 받기 그대로) |
| `/prices` 시각 vs 분봉 | AAPL 데이마켓: `/prices` `timestamp` 11:26:18·352.71인데 `/candles 1m` 11:28 봉(거래량 1)·352.74 있음 → 머리 = 일별 오늘 행 = 일봉 끝 = `/prices`, 1일 차트 끝 = 분봉 원 응답(둘이 잠깐 다를 수 있음, 지어내 맞추지 않음) |
| 상세 갱신 호출 | 15초마다 `/live`(1일이면 `?tail=`) 하나. 상세 전체(`/api/stocks/{m}/{c}`) 다시 받기 0 |

## S12d 첫 실호출 (2026-12-09 11:30~11:32 KST, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| 미리보기 = 상세 머리 | 005930·000660(국내)·AAPL(미국 시가총액 탭) 지금 값·1일 범위·52주·시가·거래량·거래대금·발행주식수 = 같은 시각 상세 응답(같은 캐시 키) |
| 새 외부 호출 | 행마다 `/stocks` 그날 1회(상세 종목 정보와 같은 키). 미리보기 15초 폴링은 `/live` 캐시 공유. 5행 빠르게 훑기 → 마지막 행 1건만 |
| 미국 거래대금 | 시가총액 탭은 순위 응답이 없어 표 거래대금 `–` → 미리보기 거래대금 칸도 빔(지어내지 않음) |
| 52주 값 | 000660 52주 최고 3,002,000(2026-06-23) — 토스 수정주가 일봉 그대로, 상세와 같음 |

## S12e 첫 실호출 (2026-12-09 11:35~11:38 KST, 국내 장 중·미국 데이마켓, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| `/orderbook` 005930 | 200, 매도 10·매수 10 단계, 잔량 정수 문자열, `timestamp` 있음 |
| `/orderbook` AAPL (가정: 미국 호가 지원) | **200**, 매도 20·매수 19 단계 → 미국도 범위 유지(`DepthFeed` kr·us) |
| `MARKET_DATA` 한도 헤더 | `x-ratelimit-limit: 15`, reset 1 → 우리 12/s(×0.8) 그대로 |
| `/trades` `count` | 최대 50(200 → 400 invalid-request, constraint min 1·max 50) → `TRADES_MAX = 50`, 화면 20 |
| 호출 | `/book` 하나 = `/orderbook` + `/trades` 각 1, 서버 4초 캐시. 프론트 5초, 펼침·탭 보임·장 열림일 때만 |

## S12f 첫 실호출 (2026-12-09 11:39~11:41 KST, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| 4경로 005930 | 모두 200 |
| 한도 그룹 (가정: `STOCK_TRADING_TREND`) | **맞음**. 한도 헤더 10(투자자별 매매와 같음), 한 창 안에서 투자자별 → 프로그램 → 신용 순으로 `remaining`이 이어서 줄어듦(같은 계수기) |
| AAPL 프로그램·공매도 | 400 → 미국은 경로표에서 Unsupported, 호출 0 |
| 최신 날짜 | 프로그램은 오늘(12-09, 잠정) 포함, 공매도·신용·대차는 전 거래일(12-08)까지 |
| 필드 | 신용 `marginLoan`·`stockLoan` 각 {new·return·balanceQuantity, balanceRate, tradingRate}(tradingRate → 공여율), 공매도 `shortSellingVolumeRate`는 null 올 수 있음 |

## S12g 첫 실호출 (2026-12-09 11:42~11:50 KST, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| `SECTOR` 한도 헤더 (가정: 0.8/s) | **다름**: `x-ratelimit-limit: 5`, reset 1 → `RATES["SECTOR"] = 4.0`(×0.8), 한 그룹 안에서 순서대로(`SERIAL`) |
| `/sectors` | 300개(대 39·중 158·소 103), depth·id 오름차순 |
| `/sectors/{id}/stocks` | 구성 합 국내 7,918행(섹터당 최대 284, 빈 섹터 16)·미국 11,409행(최대 795, 빈 31), 시가총액 내림차순. 장중 거래량·거래대금은 저장 안 함. **미국도 `currency` KRW**(원화 환산) → 화면 시가총액 열 "(원)" |
| 하루 저장 시간 | 국내·미국 동시 시작(같은 `SECTOR` 계수기 공유) 각 301호출, 약 2분 34초에 둘 다 끝(11:47:51 → 11:50:25). 429 0건. 파일 kr 424KB·us 687KB |
| 역색인 확인 | 005930 → 6곳(스마트폰제조, 컴퓨터와 주변기기, 종합반도체, 생활가전 소분류 3), AAPL → 2곳 |

## S12 QA 반려 수정 실호출 (2026-12-09 12:27~12:45 KST, 국내 장 중, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| 429 응답 | `code: rate-limit-exceeded`, `Retry-After` 없음, 그런데 한도 헤더 `x-ratelimit-remaining` **9~14 / 15** → 문서 한도(그룹 계수기) 초과가 아님. 우리 `/book` 폴링 몫은 MARKET_DATA 0.4/s |
| 그룹 계수기 | `/prices`·`/orderbook`·`/trades` 같은 계수기(15), `/candles` 따로(20). 초당 10건 연속 25건·동시 6건도 429 0 |
| 초 소수(벽시계)별 429 | 한 건씩 1초 간격: 소수 0.0·0.1·0.15에서 15~20건 중 1~6건, 0.2~0.9에서 0/75. 초당 3건(`orderbook`·`trades`·`prices`) 50초: 소수 0.08 → 11/150, 0.4 → **0/150** → 초가 바뀐 직후 구간의 상대 한도 창 문제 → `EDGE = (0.97, 0.28)` 구간엔 0.28까지 기다렸다 보냄 (D130) |
| `/rankings` `basePrice` (국내) | NXT까지 포함한 전날 마지막 체결가로 보임: 000660 1,270,000(일봉 전날 종가 1,260,000), 005930 187,000(186,200), 018260 275,500(280,500). ETF(114800·233740)·미국(NVDA 129.86)은 일봉 종가와 같음. 응답에 정규장 종가 칸 없음 (D132) |
| `/price-limits` | 기준가 칸 없음(상·하한가만) |
| 섹터 시가총액 | 회사 단위: 005930 = 보통주 5,846,278,608 × 186,200 + 우선주(005935) 802,371,203 × 154,800 = 1,212,784,139,034,000 정확히 일치. 000660 = 706,799,093 × 1,260,000 (우선주 없음) → 화면은 머리와 같은 식으로 (D131) |
| `/stocks` 일괄 | `symbols` 콤마 최대 200, `sharesOutstanding` 보통주만(005930 5,846,278,608) |

## D134 표 등락률 = 전날 정규장 종가 실호출 (2026-12-09 15:08~15:16 KST, 국내 장 중·미국 데이마켓, 개발)

| 확인 항목 | 결과 → 처리 |
|---|---|
| 국내 `basePrice` vs 일봉 전날 종가 | 000660 표 기준 1,260,000(전엔 1,270,000) = 상세 `prev.close`. 453450 `basePrice` 10,230 vs 일봉 11,100 → 표·상세 모두 +4.41% |
| 미국 `basePrice` vs 일봉 전날 종가 | NVDA 129.86·MU 665.15·SNDK 89.6 같음, **SPCX 135.12 vs 135.13 다름**. 응답 `changeRate` 소수 4자리(−0.0081)라 같은 가격에서 상세와 0.01 어긋남(TSM 0.16 vs 0.17) → 미국도 일봉 종가로 |
| 표 = 전날 종가 식 | 국내 거래대금·상승률·하락률, 미국 3탭 각 20행: `change_pct == diff(상세 prev.close, 표 가격)` 119/120, 남은 1행(미국 하락률)은 그 순간 아직 못 받아 null(pending) |
| 표 = 미리보기 = 상세 (같은 가격일 때) | 국내 37/37, 미국 55/56 일치(1행 = 위 pending). 다른 행은 가격 순간 차이(표 = `/rankings` 10초, 상세 = `/prices` 10초)뿐. 예: 005930 182,200 −2.15% ·012330 376,500 +9.13% ·NVDA 128.84 −0.79% ·SPCX 132.75 −1.76% |
| 첫 표 응답 시간 | 국내 20행 0.7~1.0초, 미국 0.2~0.9초(파일 캐시 있는 행은 0회) |
| 순서 | 순위 순서 유지 → 값 순서 뒤집힘: 국내 상승률 5·하락률 6, 미국 5·4곳(20행 중) |
| 429 | 브라우저 사용(표·미리보기·상세) 중 0건. 검증 스크립트로 120종목 미리보기+상세를 연달아 부른 구간에 10건(`remaining` 11~16, D130 창 문제), 모두 재시도로 200 |
