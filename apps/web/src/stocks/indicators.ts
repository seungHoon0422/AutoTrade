/** 보조지표 계산 한 곳 (S9a-2, D83). 순수 함수만. 공식은 docs/steps/S9a.arch.md 6절.
 * 입력 = chart.bars 종가 배열(봉 단위 그대로, 가장 이른 봉이 0). 계산이 모자란 앞부분은 null(안 그림).
 * 계산은 JS number, 표시할 때만 roundHalfUp으로 반올림한다. 해석·신호는 만들지 않는다(D89). */

export type Series = (number | null)[];

export const MA_PERIODS = [5, 20, 60, 120] as const;
export type MaPeriod = (typeof MA_PERIODS)[number];

const BB_PERIOD = 20;
const BB_WIDTH = 2;
const RSI_PERIOD = 14;
const MACD_FAST = 12;
const MACD_SLOW = 26;
const MACD_SIGNAL = 9;

/** 0에서 먼 쪽 half-up(부호 대칭). 이진 소수 오차(168.62499999…)를 15자리로 걷어 낸 뒤 반올림 */
export function roundHalfUp(value: number, decimals: number): number {
  const f = 10 ** decimals;
  const scaled = Number((Math.abs(value) * f).toPrecision(15));
  const r = Math.round(scaled) / f;
  return value < 0 ? -r : r;
}

/** 단순 이동평균: 종가 n개 평균. 첫 값 순번 n−1 */
export function sma(closes: number[], n: number): Series {
  const out: Series = new Array(closes.length).fill(null);
  for (let i = n - 1; i < closes.length; i++) {
    let sum = 0;
    for (let j = i - n + 1; j <= i; j++) sum += closes[j];
    out[i] = sum / n;
  }
  return out;
}

/** 볼린저밴드: 가운데 = 이동평균 20, 위·아래 = 가운데 ± 2 × 모표준편차(÷20). 첫 값 순번 19 */
export function bollinger(closes: number[]): { mid: Series; upper: Series; lower: Series } {
  const mid = sma(closes, BB_PERIOD);
  const upper: Series = new Array(closes.length).fill(null);
  const lower: Series = new Array(closes.length).fill(null);
  for (let i = BB_PERIOD - 1; i < closes.length; i++) {
    const m = mid[i] as number;
    let sq = 0;
    for (let j = i - BB_PERIOD + 1; j <= i; j++) sq += (closes[j] - m) ** 2;
    const sd = Math.sqrt(sq / BB_PERIOD);
    upper[i] = m + BB_WIDTH * sd;
    lower[i] = m - BB_WIDTH * sd;
  }
  return { mid, upper, lower };
}

/** RSI 14: 첫 평균 상승·하락 = 처음 14개 변화의 단순평균, 이후 Wilder (a×13 + x)/14.
 * RSI = 100 × G/(G+L), G+L = 0이면 50. 첫 값 순번 14 */
export function rsi(closes: number[]): Series {
  const n = RSI_PERIOD;
  const out: Series = new Array(closes.length).fill(null);
  if (closes.length <= n) return out;
  let g = 0;
  let l = 0;
  for (let i = 1; i <= n; i++) {
    const d = closes[i] - closes[i - 1];
    if (d > 0) g += d;
    else l -= d;
  }
  g /= n;
  l /= n;
  const value = () => (g + l === 0 ? 50 : (100 * g) / (g + l));
  out[n] = value();
  for (let i = n + 1; i < closes.length; i++) {
    const d = closes[i] - closes[i - 1];
    g = (g * (n - 1) + Math.max(d, 0)) / n;
    l = (l * (n - 1) + Math.max(-d, 0)) / n;
    out[i] = value();
  }
  return out;
}

/** EMA_k: α = 2/(k+1), 첫 값 = 처음 k개 단순평균. values의 null 아닌 첫 순번부터 센다 */
export function ema(values: Series, k: number): Series {
  const out: Series = new Array(values.length).fill(null);
  const start = values.findIndex((v) => v !== null);
  if (start < 0 || values.length - start < k) return out;
  let sum = 0;
  for (let i = start; i < start + k; i++) sum += values[i] as number;
  let prev = sum / k;
  out[start + k - 1] = prev;
  const a = 2 / (k + 1);
  for (let i = start + k; i < values.length; i++) {
    prev = a * (values[i] as number) + (1 - a) * prev;
    out[i] = prev;
  }
  return out;
}

/** MACD 12·26·9: MACD = EMA12 − EMA26(첫 값 순번 25), 시그널 = MACD의 EMA9(33), 차이 = MACD − 시그널 */
export function macd(closes: number[]): { macd: Series; signal: Series; hist: Series } {
  const fast = ema(closes, MACD_FAST);
  const slow = ema(closes, MACD_SLOW);
  const line: Series = closes.map((_, i) => (fast[i] !== null && slow[i] !== null ? (fast[i] as number) - (slow[i] as number) : null));
  const signal = ema(line, MACD_SIGNAL);
  const hist: Series = line.map((v, i) => (v !== null && signal[i] !== null ? v - (signal[i] as number) : null));
  return { macd: line, signal, hist };
}
