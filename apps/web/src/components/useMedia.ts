import { useEffect, useState } from "react";

/** 미디어쿼리 값. CSS 변수를 못 써서 폭은 숫자로 쓴다(tokens.css --bp-md 참고) */
export const MOBILE = "(max-width: 767px)";
/** 종목 화면 넓은 배치 (S10b·S10c design 0절) */
export const WIDE = "(min-width: 1280px)";
/** 터치 기기. 자동 포커스로 자판이 뜨지 않게 */
export const COARSE = "(pointer: coarse)";

export function matches(query: string): boolean {
  return typeof window !== "undefined" && window.matchMedia(query).matches;
}

export function useMedia(query: string): boolean {
  const [on, setOn] = useState(() => matches(query));
  useEffect(() => {
    const mq = window.matchMedia(query);
    const update = () => setOn(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, [query]);
  return on;
}
