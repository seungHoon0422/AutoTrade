/** 결과 줄 계산 (S5b.spec "화면에 필요한 것"). import 없는 순수 함수라 node로 바로 테스트한다(compare.test.mjs). */

interface Final {
  final_krw: number;
  pnl_krw: number;
}

/** 바꾸면이 지금보다 낮을 때만 그 차이(원, 양수). 같거나 높으면 null → 차이 줄 없음 */
export function shortfall(current: Final, proposed: Final): number | null {
  const gap = current.final_krw - proposed.final_krw;
  return gap > 0 ? gap : null;
}

/** 맡긴 돈 = 최종 금액 − 손익 (API를 넓히지 않고 계산, S5b.design 카드와 달리 7) */
export function capitalOf(current: Final): number {
  return current.final_krw - current.pnl_krw;
}
