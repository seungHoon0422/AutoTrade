/** 화면 공용 표시 형식. */
import type { Market } from "./api";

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

/** 1주 가격 (시장 통화): 미국 "$1,234.50"(소수 둘째 자리 고정), 국내 formatWon */
export function formatPrice(value: number, market: Market): string {
  if (market === "kr") return formatWon(value);
  const [int, frac] = value.toFixed(2).split(".");
  return `$${withCommas(Number(int))}.${frac}`;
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

/** 손익 원: 0 → "0 원", 양수 → "+3만 원", 음수 → "−3만 원"(U+2212) */
export function formatSignedWon(value: number): string {
  const n = Math.round(value);
  if (n === 0) return formatWon(0);
  return `${n > 0 ? "+" : "\u2212"}${formatWon(Math.abs(n))}`;
}

/** 손익 %: 0 → "0%", 그 밖은 소수 둘째 자리 고정 "+0.30%" / "−6.76%" */
export function formatSignedPct(value: number): string {
  if (value === 0) return "0%";
  return `${value > 0 ? "+" : "\u2212"}${formatAbsPct(value)}`;
}

/** 부호 없는 소수 둘째 자리 고정 "0.30%" (화면 읽기 문장용) */
export function formatAbsPct(value: number): string {
  return `${Math.abs(value).toFixed(2)}%`;
}

/** "2025-01-02" → "2025년 1월 2일" / 연도 없이 "1월 2일". 시간대 변환 없이 글자 그대로 읽는다 */
export function formatDate(iso: string, withYear = false): string {
  const [y, m, d] = iso.split("-").map(Number);
  return withYear ? `${y}년 ${m}월 ${d}일` : `${m}월 ${d}일`;
}

/** UTC ISO → 브라우저 로컬 날짜 "M월 D일" (변경 이력 목록) */
export function formatLocalDay(iso: string): string {
  const d = new Date(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일`;
}

/** 부호 붙은 1주 가격: 국내 formatSignedWon("+500 원"), 미국 "+$1.25" / "−$1.25"(U+2212). 0 → 부호 없음 */
export function formatSignedPrice(value: number, market: Market): string {
  if (market === "kr") return formatSignedWon(value);
  if (value === 0) return formatPrice(0, market);
  return `${value > 0 ? "+" : "−"}${formatPrice(Math.abs(value), market)}`;
}

/** 촘촘한 자리(범례·일별 표·축)의 숫자: 자릿수 고정, 천 단위 쉼표, 단위 없음. "59,500" / "161.25" / "−134"(U+2212) */
export function formatNum(value: number, decimals: number): string {
  const [int, frac] = Math.abs(value).toFixed(decimals).split(".");
  const sign = value < 0 && Number(Math.abs(value).toFixed(decimals)) !== 0 ? "−" : "";
  return `${sign}${withCommas(Number(int))}${frac ? `.${frac}` : ""}`;
}

/** 거래량·주식 수: 1만 미만 "9,876", 그 위는 만 단위 반올림 "300만" / "1억 2,345만" / "50억" */
export function formatCount(value: number): string {
  const v = Math.round(value);
  if (Math.abs(v) < 10_000) return withCommas(v);
  const n = Math.round(v / 10_000);
  const eok = Math.floor(n / 10_000);
  const man = n % 10_000;
  const parts: string[] = [];
  if (eok) parts.push(`${withCommas(eok)}억`);
  if (man) parts.push(`${withCommas(man)}만`);
  return parts.join(" ");
}

/** 시가총액: 억 아래 반올림, 조·억 원. "297조 5,000억 원" / "8,000억 원". 1억 미만은 formatWon */
export function formatCap(value: number): string {
  const n = Math.round(value / 100_000_000);
  if (n === 0) return formatWon(value);
  const jo = Math.floor(n / 10_000);
  const eok = n % 10_000;
  const parts: string[] = [];
  if (jo) parts.push(`${withCommas(jo)}조`);
  if (eok) parts.push(`${withCommas(eok)}억`);
  return `${parts.join(" ")} 원`;
}

/** 거래대금·시가총액 짧게 (S10b 표): 1조 이상 "866.5조"(소수 한 자리, .0은 뺌), 1억 이상 "146억", 그 아래 "5,000만" */
export function formatEok(value: number): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "−" : "";
  if (abs >= 1e12) {
    const jo = Math.round(abs / 1e11) / 10;
    const [int, frac] = jo.toFixed(1).split(".");
    return `${sign}${withCommas(Number(int))}${frac === "0" ? "" : `.${frac}`}조`;
  }
  if (abs >= 1e8) return `${sign}${withCommas(Math.round(abs / 1e8))}억`;
  return `${sign}${withCommas(Math.round(abs / 1e4))}만`;
}
