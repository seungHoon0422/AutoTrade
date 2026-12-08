/** 지금 값 폴링 (S11 0절): 처음 한 번 부르고, 응답마다 다음 부를 때를 정한다(delayOf). null이면 멈춤.
 * 탭이 안 보이면 부르지 않고 미뤄 두었다가 보이면 바로 부른다. 실패하면 직전 값을 그대로 두고 같은 간격으로 다시.
 * key가 바뀌면 값을 비우고 처음부터. 늦게 온 앞 응답은 버린다. */
import { useEffect, useRef, useState } from "react";
import type { ChartRange, Live } from "../api";
import { isOpen } from "./liveMath";

const FAIL_RETRY_MS = 30_000;

export function usePoll<T>(
  key: string | null,
  load: () => Promise<T>,
  delayOf: (value: T, nowMs: number) => number | null,
): T | null {
  const [value, setValue] = useState<{ key: string; v: T } | null>(null);
  const loadRef = useRef(load);
  loadRef.current = load;
  const delayRef = useRef(delayOf);
  delayRef.current = delayOf;

  useEffect(() => {
    if (key === null) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending = false; // 안 보이는 동안 부를 때가 됨
    let last: T | null = null;

    const schedule = (ms: number | null) => {
      clearTimeout(timer);
      if (ms === null) return;
      timer = setTimeout(run, ms);
    };
    async function run() {
      if (!alive) return;
      if (document.hidden) {
        pending = true;
        return;
      }
      pending = false;
      try {
        const v = await loadRef.current();
        if (!alive) return;
        last = v;
        setValue({ key: key as string, v });
        schedule(delayRef.current(v, Date.now()));
      } catch {
        if (!alive) return;
        // 직전 값 유지. 처음부터 실패면 화면은 지난 종가 그대로
        schedule(last === null ? FAIL_RETRY_MS : (delayRef.current(last, Date.now()) ?? null));
      }
    }
    const onVisible = () => {
      if (!document.hidden && pending) void run();
    };
    document.addEventListener("visibilitychange", onVisible);
    void run();
    return () => {
      alive = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [key]);

  return value && value.key === key ? value.v : null;
}

/** 1일(분봉) 차트는 장 열림이면 지금 값이 새로 올 때마다 다시 받는다(S11d, 같은 주기). 기간을 바꾼 순간엔 안 부름 */
export function useMinuteRefresh(range: ChartRange, live: Live | null, refresh: () => void) {
  const open = isOpen(live?.session);
  const seen = useRef(live);
  useEffect(() => {
    if (seen.current === live) return; // 새 응답(15초)마다 한 번
    seen.current = live;
    if (range === "1d" && open) refresh();
  }, [range, open, live, refresh]);
}
