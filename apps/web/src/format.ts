/** 화면 공용 표시 형식. */

/** UTC ISO → 브라우저 로컬 "YYYY.MM.DD HH:mm" (성향 진단 결과·내 에이전트 머리 줄) */
export function formatLocal(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}.${p(d.getMonth() + 1)}.${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** 천 단위 쉼표 (로캘과 무관하게) */
function withCommas(n: number): string {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/** 원 금액 → "1억 2,345만 6,789 원". 원 단위 반올림, 0인 부분은 뺀다. 0 → "0 원" */
export function formatWon(value: number): string {
  const n = Math.round(value);
  if (n === 0) return "0 원";
  const eok = Math.floor(n / 100_000_000);
  const man = Math.floor((n % 100_000_000) / 10_000);
  const rest = n % 10_000;
  const parts: string[] = [];
  if (eok) parts.push(`${withCommas(eok)}억`);
  if (man) parts.push(`${withCommas(man)}만`);
  if (rest) parts.push(withCommas(rest));
  return `${parts.join(" ")} 원`;
}

/** 소수 둘째 자리까지, 끝의 0은 지움: 3 → "3%", 0.75 → "0.75%" */
export function formatPct(value: number): string {
  return `${Math.round(value * 100) / 100}%`;
}
