/** 지표 펼침 메뉴 (S10a.design 2절). 줄 전체가 누르는 자리, 눌러도 열린 채(여러 개 켜기).
 * 닫힘: 버튼 다시 누름, 메뉴 밖 누름, Esc(포커스는 버튼으로), Tab(다음으로), 기간·봉·차트형 바꿈(ChartToolbar). 켠 상태는 유지. */
import { useEffect, useRef, type KeyboardEvent } from "react";
import Tooltip from "../components/Tooltip";
import { MA_PERIODS } from "./indicators";
import { TEXT } from "./stockText";
import { countOn, SWATCH, type Toggles } from "./toggles";

interface Item {
  key: keyof Toggles;
  label: string;
  tip: string;
}

const PRICE_ITEMS: Item[] = [
  ...MA_PERIODS.map((n) => ({ key: `ma${n}` as keyof Toggles, label: TEXT.maAria(n), tip: TEXT.tipMa(n) })),
  { key: "bb", label: TEXT.bollinger, tip: TEXT.tipBollinger },
];

/** 1일(분봉)에서 흐린 줄 (S11d): 켜 둔 건 체크 유지, 누를 수 없음 */
const MINUTE_DIM: Partial<Record<keyof Toggles, string>> = { bb: TEXT.bollinger, rsi: TEXT.rsi, macd: TEXT.macd };

interface IndicatorMenuProps {
  show: Toggles;
  /** 지금 그리는 것(버튼 숫자) */
  drawn: Toggles;
  minute: boolean;
  hasVolume: boolean;
  open: boolean;
  setOpen: (open: boolean) => void;
  onToggle: (key: keyof Toggles) => void;
}

export default function IndicatorMenu({ show, drawn, minute, hasVolume, open, setOpen, onToggle }: IndicatorMenuProps) {
  const wrapRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const lower: Item[] = [
    ...(hasVolume ? [{ key: "volume" as const, label: TEXT.volume, tip: TEXT.tipVolume }] : []),
    { key: "rsi", label: TEXT.rsi, tip: TEXT.tipRsi },
    { key: "macd", label: TEXT.macd, tip: TEXT.tipMacd },
  ];
  const n = countOn(drawn, hasVolume);

  const items = () => Array.from(menuRef.current?.querySelectorAll<HTMLButtonElement>("[role=menuitemcheckbox]") ?? []);

  // 열면 첫 줄 포커스, 메뉴 밖을 누르면 닫힘
  useEffect(() => {
    if (!open) return;
    items()[0]?.focus();
    const onDown = (e: PointerEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open, setOpen]);

  function onMenuKey(e: KeyboardEvent<HTMLDivElement>) {
    const list = items();
    const at = list.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = e.key === "ArrowDown" ? (at + 1) % list.length : (at - 1 + list.length) % list.length;
      list[next]?.focus();
    } else if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      buttonRef.current?.focus();
    } else if (e.key === "Tab") {
      setOpen(false); // 포커스를 버튼에 두면 브라우저가 그다음으로 옮긴다
      buttonRef.current?.focus();
    }
  }

  const row = (item: Item) => {
    const color = SWATCH[item.key];
    const dimName = minute ? MINUTE_DIM[item.key] : undefined;
    return (
      <Tooltip key={item.key} text={dimName ? TEXT.tipFromMonth(dimName) : item.tip} side="left">
        <button
          type="button"
          role="menuitemcheckbox"
          aria-checked={show[item.key]}
          aria-disabled={dimName ? true : undefined}
          tabIndex={-1}
          className={dimName ? "ind-menu-row is-dim" : "ind-menu-row"}
          onClick={() => !dimName && onToggle(item.key)}
        >
          <span className="ind-menu-check" aria-hidden="true" />
          <span className="ind-menu-swatch" style={color ? { background: color } : undefined} aria-hidden="true" />
          <span>{item.label}</span>
        </button>
      </Tooltip>
    );
  };

  return (
    <span ref={wrapRef} className="ind-menu-wrap">
      <Tooltip text={TEXT.tipIndicator}>
        <button
          ref={buttonRef}
          type="button"
          className={open ? "stock-range ind-button is-on" : "stock-range ind-button"}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label={TEXT.indicatorCount(n)}
          onClick={() => setOpen(!open)}
        >
          <span aria-hidden="true">
            {TEXT.indicatorButton}
            {n > 0 && <span className="ind-button-count"> {n}</span>}
          </span>
          <span className="ind-button-chevron" aria-hidden="true" />
        </button>
      </Tooltip>
      {open && (
        <div ref={menuRef} className="ind-menu" role="menu" aria-label={TEXT.indicatorGroup} onKeyDown={onMenuKey}>
          {PRICE_ITEMS.map(row)}
          <div className="ind-menu-sep" role="separator" />
          {lower.map(row)}
        </div>
      )}
    </span>
  );
}
