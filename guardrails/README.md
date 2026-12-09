AI·하네스 생성기 수정 금지

# guardrails/

리스크 한도·평가기·실행 모드. 사람이 직접 커밋한 변경만 반영한다.

- 하네스 생성기(`apps/api/app/harness_builder.py`)는 이 폴더를 import·읽기·쓰기 하지 않는다.
- `defaults.yaml`: 실행 모드 기본값. 기본은 모의(`paper`).
- `backtest.yaml`: 백테스트 평가 조건(연 단위 구간 5개, 기준 금액, 체결 규칙). 하네스가 기간을 고르지 못하게 여기 둔다 (D29·D135).
- `universe.yaml`: 구간마다 시장별 시가총액 상위 10 스냅샷(as_of = 그 시장의 구간 첫 거래일). 코드는 따옴표 문자열 (D30·D135).
- `costs.yaml`: 수수료·세금·환전 비용 표(적용 시작일별 행, 출처 메모). 슬리피지·양도세·배당은 제외 (D135·D136).
- 읽는 코드와 평가기는 `apps/api/app/guardrails/` 한 곳(`__init__.py` 로더, `evaluate.py` 평가기). 엔진·하네스 생성기는 이 패키지를 import하지 않는다.
