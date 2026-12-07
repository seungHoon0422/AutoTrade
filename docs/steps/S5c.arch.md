# S5c 아키텍처 — 자동 적용 스위치 안전장치

결정 근거: `docs/DECISIONS.md` D57~D66 (D23·D24·D42·D45·D49·D52~D56 위에). 스키마 변경 없음(S5a에서 자리 잡음). 여기 없는 것은 만들지 않는다.

## 1. 자동 경로 = 수동 승인과 같은 함수 (D57)

```
after_run 1~7 (그대로)
8. user_settings.auto_apply_enabled() 거짓 → 끝 (pending, S5b와 같음)
   auto_apply(conn, user_id, proposal_id, source):
     a. validate(...)                       ← S5b 수동 검증과 같은 함수 (runs.execute_validation, tx2)
        PriceError · ConditionsChanged · StrategyError · AlreadyValidated → 끝 (pending, 이벤트 없음, log만)   D58
     b. v = _get(...)["validation"]          ← 비교 값은 DB의 근거 실행·검증 실행 summary에서만
     c. 스위치 다시 읽기. 꺼졌으면 끝 (검증 붙은 pending)                                                     D60
     d. changes.auto_apply_allows(v.current.final_krw, v.proposed.final_krw)
        참 → _commit(by="auto", status="auto_applied", detail)    ← approve와 같은 _commit (tx3)
        거짓 → held 행 1개 (tx3)
```

```python
# proposals.py — approve의 본문을 _commit으로 빼고 두 길이 같이 쓴다
def _commit(conn, user_id: int, proposal_id: int, *, by: Literal["user", "auto"],
            status: Literal["approved", "auto_applied"], detail: dict) -> dict:
    """열림·검증 있음·기준 버전 = 지금(Stale) 확인 → _applied_files(check_change → apply_change → parse_strategy)
    → with conn: versions.append(meta.by=by) + proposal_events(status, actor=by, detail)."""

def approve(conn, user_id, proposal_id) -> dict:          # S5b, 동작 그대로
    return _commit(conn, user_id, proposal_id, by="user", status="approved", detail={})

def auto_apply(conn, user_id, proposal_id, source) -> None:   # S5c, after_run 8단계에서만 호출
    ...

# detail (held·auto_applied 공통, JSON 키 추가만이라 스키마 그대로)
# {"rule": "final_gte_current", "current_final_krw": int, "proposed_final_krw": int, "switch_log_id": int}
```

## 2. 트랜잭션 경계 (D59)
tx1 제안 INSERT → tx2 검증 run INSERT → tx3 (append + auto_applied) 또는 held. 셋을 묶지 않는다.
중간에 죽으면 "pending" 또는 "검증 붙은 pending"만 남는다. 적용 없이 기록만 남는 쪽이라 안전하고, 사용자가 S5b 버튼으로 이어 간다.

## 3. 설정 API (D62·D63)
`PUT /api/settings/auto-apply` 입력 `{"enabled": StrictBool}`, 다른 키 `extra="forbid"` → 422. 에이전트 없으면 409 `no_agent`. 같은 값이면 행 추가 없이 200.

## 4. AI가 스위치를 켜는 길이 없음 — 테스트 (D66)
`test_import_boundaries` 확장 (S5a.arch 7절 + 아래).
| 검사 | 기대 |
|---|---|
| AST 이름 `set_auto_apply` 쓰는 파일 | `user_settings.py`(정의)·`routes.py`뿐, routes 안에서도 PUT 핸들러 함수 안에서만 |
| 소스 문자열 `auto_apply_log` + `INSERT` | `user_settings.py`뿐. `UPDATE`·`DELETE`와 같이 나오는 곳 0 |
| `user_settings` import | proposer·guardrails·versions·runs·backtest·harness_builder 0 |
| `auto_apply_allows` 호출 / `auto_apply` 호출 | 둘 다 `proposals.py`뿐(라우트가 자동 적용을 직접 못 부름) |
| 하네스 files·`changes.ALLOWED` | `auto_apply` 글자 0 (제안으로 스위치를 바꿀 수 없음) |
| 동작 | 꺼짐·켜짐·적용·보류 모든 흐름에서 `auto_apply_log` 행 수는 PUT 때만 바뀜 |
| 같은 함수 | spy로 자동 경로가 `runs.execute_validation`·`changes.check_change`·`versions.append`를 각 1번 부름 |

## 하지 않음
자동 검증 재시도, 실패 이유 이벤트, 스위치 끌 때 열린 제안 처리, 실전 모드 분기(C2, D65), 문턱 숫자의 `guardrails/` 파일 이동(사용자 요청 시).
