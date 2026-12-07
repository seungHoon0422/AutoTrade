"""18조합 매핑 검증 — docs/steps/S1.md "18조합" 표와 대조."""
import pytest

from app import harness_builder

# 종목 수 / 1회 비중 / 손절 (S1.md 표 그대로)
TABLE = {
    "conservative": {"beginner·kr": "5/5/3", "beginner·us": "5/5/5", "intermediate·kr": "5/10/3",
                     "intermediate·us": "5/10/5", "expert·kr": "5/15/3", "expert·us": "5/15/5"},
    "balanced": {"beginner·kr": "4/10/5", "beginner·us": "4/10/7", "intermediate·kr": "4/15/5",
                 "intermediate·us": "4/15/7", "expert·kr": "4/20/5", "expert·us": "4/20/7"},
    "aggressive": {"beginner·kr": "3/20/8", "beginner·us": "3/20/10", "intermediate·kr": "3/25/8",
                   "intermediate·us": "3/25/10", "expert·kr": "3/30/8", "expert·us": "3/30/10"},
}
CASES = [
    (risk, *col.split("·"), expected)
    for risk, row in TABLE.items()
    for col, expected in row.items()
]


@pytest.mark.parametrize("risk,experience,market,expected", CASES)
def test_mapping_matches_table(risk, experience, market, expected):
    profile = {"experience": experience, "risk": risk, "market": market}
    files = harness_builder.build_files(profile)

    assert set(files) == set(harness_builder.TEMPLATE_FILES)
    assert all("${" not in text for text in files.values())

    kv = harness_builder.key_values(files)
    n, size, stop = (int(x) for x in expected.split("/"))
    assert kv == {"max_positions": n, "position_size_pct": size, "stop_loss_pct": stop}

    # 근거(base + adj)가 저장된 값과 일치
    for key, b in harness_builder.basis(profile).items():
        assert b["base"] + b["adj"] == kv[key]
