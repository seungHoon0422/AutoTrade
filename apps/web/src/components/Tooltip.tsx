/** 한 줄 설명 (S10a.design 3절, S10b도 씀). 마우스 올리고 400ms, 키보드 포커스(:focus-visible)는 바로, 벗어나면 바로 사라짐.
 * 767px 이하는 없음(손가락은 누르면 바로 동작). 예외: tapOnMobile이면 누를 때 2초 떴다 사라짐(흐린 봉 버튼).
 * 떠 있는 자리는 position: fixed라 가로 스크롤 묶음·메뉴 안에서도 안 잘린다. 화면 끝이면 안쪽으로 밀림. */
import {
  cloneElement,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
  type MouseEvent,
  type ReactElement,
} from "react";
import { createPortal } from "react-dom";
import { matches, MOBILE } from "./useMedia";
import "./Tooltip.css";

const HOVER_DELAY_MS = 400;
const TAP_SHOW_MS = 2000;
const GAP = 4; // 아래 4 (design 3절)
const SIDE_GAP = 8; // 메뉴 왼쪽
const EDGE = 8; // 화면 끝 여백

type TriggerProps = {
  "aria-describedby"?: string;
  onMouseEnter?: (e: MouseEvent<HTMLElement>) => void;
  onMouseLeave?: (e: MouseEvent<HTMLElement>) => void;
  onFocus?: (e: FocusEvent<HTMLElement>) => void;
  onBlur?: (e: FocusEvent<HTMLElement>) => void;
  onClick?: (e: MouseEvent<HTMLElement>) => void;
};

interface TooltipProps {
  text: string;
  /** below: 아래 4 가운데 / left: 왼쪽, 그 줄 높이 가운데 (메뉴 줄) */
  side?: "below" | "left";
  /** 767px 이하에서 누르면 2초 보임 */
  tapOnMobile?: boolean;
  children: ReactElement<TriggerProps>;
}

export default function Tooltip({ text, side = "below", tapOnMobile = false, children }: TooltipProps) {
  const id = useId();
  const [anchor, setAnchor] = useState<DOMRect | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const tipRef = useRef<HTMLSpanElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const hide = useCallback(() => {
    clearTimeout(timer.current);
    setAnchor(null);
    setPos(null);
  }, []);

  useEffect(() => () => clearTimeout(timer.current), []);

  // 떠 있는 동안 스크롤하면 자리가 어긋나므로 닫는다
  useEffect(() => {
    if (!anchor) return;
    window.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
    return () => {
      window.removeEventListener("scroll", hide, true);
      window.removeEventListener("resize", hide);
    };
  }, [anchor, hide]);

  useLayoutEffect(() => {
    const tip = tipRef.current;
    if (!anchor || !tip) return;
    const w = tip.offsetWidth;
    const h = tip.offsetHeight;
    const maxLeft = window.innerWidth - EDGE - w;
    if (side === "left") {
      setPos({ left: Math.max(EDGE, anchor.left - SIDE_GAP - w), top: anchor.top + anchor.height / 2 - h / 2 });
    } else {
      const left = anchor.left + anchor.width / 2 - w / 2;
      setPos({ left: Math.max(EDGE, Math.min(maxLeft, left)), top: anchor.bottom + GAP });
    }
  }, [anchor, side, text]);

  const p = children.props;
  const trigger = cloneElement(children, {
    "aria-describedby": id,
    onMouseEnter(e: MouseEvent<HTMLElement>) {
      p.onMouseEnter?.(e);
      if (matches(MOBILE)) return;
      const el = e.currentTarget;
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setAnchor(el.getBoundingClientRect()), HOVER_DELAY_MS);
    },
    onMouseLeave(e: MouseEvent<HTMLElement>) {
      p.onMouseLeave?.(e);
      if (!matches(MOBILE)) hide();
    },
    onFocus(e: FocusEvent<HTMLElement>) {
      p.onFocus?.(e);
      if (!matches(MOBILE) && e.currentTarget.matches(":focus-visible")) setAnchor(e.currentTarget.getBoundingClientRect());
    },
    onBlur(e: FocusEvent<HTMLElement>) {
      p.onBlur?.(e);
      if (!matches(MOBILE)) hide();
    },
    onClick(e: MouseEvent<HTMLElement>) {
      p.onClick?.(e);
      if (!tapOnMobile || !matches(MOBILE)) return;
      clearTimeout(timer.current);
      setAnchor(e.currentTarget.getBoundingClientRect());
      timer.current = setTimeout(hide, TAP_SHOW_MS);
    },
  });

  return (
    <>
      {trigger}
      {createPortal(
        <span
          ref={tipRef}
          id={id}
          role="tooltip"
          className="tooltip"
          hidden={!anchor}
          style={pos ? { left: pos.left, top: pos.top } : { visibility: "hidden" }}
        >
          {text}
        </span>,
        document.body,
      )}
    </>
  );
}
