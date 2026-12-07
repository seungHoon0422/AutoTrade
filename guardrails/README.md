AI·하네스 생성기 수정 금지

# guardrails/

리스크 한도·평가기·실행 모드. 사람이 직접 커밋한 변경만 반영한다.

- 하네스 생성기(`apps/api/app/harness_builder.py`)는 이 폴더를 import·읽기·쓰기 하지 않는다.
- `defaults.yaml`: 실행 모드 기본값. 기본은 모의(`paper`).
