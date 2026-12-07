# harness/

템플릿. 리스크 한도·모드는 여기 두지 않음 (`guardrails/` 전용).

- 사용자별·버전별 하네스는 DB(`harness_versions.files`)에 저장한다. 이 폴더는 v1을 만들 때 쓰는 원본이다.
- 자리표시자는 `${이름}` (Python `string.Template`). 값은 `apps/api/app/harness_builder.py`의 매핑 규칙이 채운다.
- 파일 4종: `prompts/system.md`, `strategy.yaml`, `workflow.yaml`, `tools.yaml`.
