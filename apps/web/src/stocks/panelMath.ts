/** 상세 오른쪽 패널(S12e·f·g) 순수 계산: 패널 탭 주소 값, 호가 줄, 초 단위 한국 시각, 동향 숫자.
 * 해석·합계·비율은 만들지 않는다(D124·D125). panelMath.test.mjs로 확인한다. */
import type { BookLevel } from "../api";

export type PanelTab = "daily" | "book" | "flow" | "sector";
export const PANEL_TABS: readonly PanelTab[] = ["daily", "book", "flow", "sector"];

/** ?panel= 값 → 탭. 모르는 값·없는 탭(섹터 안 속함)은 기본 탭(일별 시세) */
export function panelOf(raw: string | null, available: readonly PanelTab[]): PanelTab {
  const t = PANEL_TABS.find((x) => x === raw);
  return t && available.includes(t) ? t : "daily";
}

const KST_SEC = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

/** ISO → 한국 시각 {day, m, d, hms, hm, spoken}. 이상한 값이면 null */
export function kstSec(iso: string): { day: string; m: number; d: number; h: number; min: number; s: number; hms: string; hm: string } | null {
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return null;
  const parts = KST_SEC.formatToParts(t);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  const m = Number(get("month"));
  const d = Number(get("day"));
  const p2 = (n: number) => String(n).padStart(2, "0");
  const h = Number(get("hour"));
  const min = Number(get("minute"));
  const s = Number(get("second"));
  return {
    day: `${get("year")}-${p2(m)}-${p2(d)}`,
    m,
    d,
    h,
    min,
    s,
    hms: `${p2(h)}:${p2(min)}:${p2(s)}`,
    hm: `${p2(h)}:${p2(min)}`,
  };
}

/** 호가 기준 시각 글자 (S12e.design): 오늘이면 "HH:MM:SS", 아니면 "M월 D일 HH:MM". 화면 읽기는 "H시 M분 S초" */
export function bookClock(iso: string, today: string): { text: string; spoken: string } | null {
  const k = kstSec(iso);
  if (!k) return null;
  if (k.day === today) return { text: k.hms, spoken: `${k.h}시 ${k.min}분 ${k.s}초` };
  return { text: `${k.m}월 ${k.d}일 ${k.hm}`, spoken: `${k.m}월 ${k.d}일 ${k.h}시 ${k.min}분` };
}

export interface BookRow {
  side: "ask" | "bid";
  price: number;
  volume: number;
  /** 잔량 막대 길이 비율 0~1 = 잔량 ÷ 보이는 모든 단계 중 가장 큰 잔량 */
  ratio: number;
  /** 현재가와 같은 가격 단계 */
  now: boolean;
}

/** 호가 표 줄 (S12e.design): 위 = 매도(높은 가격 → 낮은 가격), 아래 = 매수(높은 가격 → 낮은 가격).
 * limit가 있으면 경계에 가까운 쪽으로 매도·매수 각각 그 수만. 비율은 보이는 단계 안에서만. 합계·비율 줄 없음 */
export function bookRows(asks: BookLevel[], bids: BookLevel[], price: number | null, limit: number | null = null): BookRow[] {
  const a = limit === null ? asks : asks.slice(0, limit); // asks 낮은 가격순 → 앞이 경계 쪽
  const b = limit === null ? bids : bids.slice(0, limit); // bids 높은 가격순 → 앞이 경계 쪽
  const max = Math.max(0, ...a.map((x) => x.volume), ...b.map((x) => x.volume));
  const row = (side: "ask" | "bid", x: BookLevel): BookRow => ({
    side,
    price: x.price,
    volume: x.volume,
    ratio: max > 0 ? x.volume / max : 0,
    now: price !== null && x.price === price,
  });
  return [...a.slice().reverse().map((x) => row("ask", x)), ...b.map((x) => row("bid", x))];
}

/** 가격 색: 전날 종가보다 높으면 up, 낮으면 down, 같거나 모르면 없음 (S9a 등락 숫자 규칙) */
export function priceTone(price: number, prevClose: number | null): "up" | "down" | null {
  if (prevClose === null || price === prevClose) return null;
  return price > prevClose ? "up" : "down";
}

/** 수량 글자: 천 단위, 소수(미국 소수 수량)는 있는 자리까지 */
export function formatQty(v: number): string {
  return v.toLocaleString("en-US", { maximumFractionDigits: 6 });
}

/** 동향 주식 수·금액(부호 있는 값): 부호 + 천 단위. 절댓값이 기준 이상이면 만 단위(S11g 규칙: 1,000만부터, 375는 100만부터 소수 1자리) */
export function formatFlowShares(v: number, mobile: boolean, signed = true): { text: string; full: string | null } {
  const sign = !signed ? (v < 0 ? "−" : "") : v > 0 ? "+" : v < 0 ? "−" : "";
  const abs = Math.abs(v);
  const full = `${sign}${abs.toLocaleString("en-US")}`;
  if (mobile && abs >= 1_000_000) {
    const man = Math.round(abs / 1000) / 10;
    return { text: `${sign}${man.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}만`, full };
  }
  if (!mobile && abs >= 10_000_000) return { text: `${sign}${Math.round(abs / 10_000).toLocaleString("en-US")}만`, full };
  return { text: full, full: null };
}

/** 비율 칸: 응답에서 ×100 소수 2자리로 온 값 → "3.21%", null → "-" */
export function formatRate(v: number | null): string {
  return v === null ? "-" : `${v.toFixed(2)}%`;
}
