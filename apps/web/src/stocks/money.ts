/** 값 모양 (S9a·S9b design): 종목은 formatPrice("5만 9,500 원", "$161.25"), 지수는 단위 없이 소수 2자리("5,223.94"),
 * 원/달러는 "1,463.50 원". 같은 화면 부품(머리·범례·시세 표)이 이 둘만 바꿔 쓴다. */
import type { Market } from "../api";
import { formatNum, formatPrice, formatSignedPrice } from "../format";

export interface Money {
  /** 부호 없는 값 */
  price: (value: number) => string;
  /** 부호 붙은 차이: "+500 원" / "−17.61" / "+2.50 원". 0은 부호 없음 */
  signed: (value: number) => string;
}

export function stockMoney(market: Market): Money {
  return { price: (v) => formatPrice(v, market), signed: (v) => formatSignedPrice(v, market) };
}

/** unit "point" = 단위 없음, "KRW" = 원 */
export function indexMoney(unit: "point" | "KRW", decimals: number): Money {
  const suffix = unit === "KRW" ? " 원" : "";
  return {
    price: (v) => `${formatNum(v, decimals)}${suffix}`,
    signed: (v) => `${v > 0 ? "+" : ""}${formatNum(v, decimals)}${suffix}`,
  };
}
