import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { isSelected, MENU } from "../menu";

/** 767px 이하에서만 보이는 토글 메뉴. 패널은 헤더 바로 아래 전체 폭으로 펼친다. */
export default function MobileMenu() {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();

  // 경로 변경 시 닫기
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  // 바깥 탭, Esc 로 닫기
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div className="mobile-menu" ref={rootRef}>
      <button
        type="button"
        className="mobile-menu-toggle"
        aria-expanded={open}
        aria-controls="mobile-menu-panel"
        onClick={() => setOpen((v) => !v)}
      >
        {open ? "닫기" : "메뉴"}
      </button>
      <nav id="mobile-menu-panel" className="mobile-menu-panel" aria-label="주 메뉴" hidden={!open}>
        {MENU.map((item) => (
          <Link
            key={item.path}
            to={item.path}
            className="mobile-menu-item"
            aria-current={isSelected(item, pathname) ? "page" : undefined}
            onClick={() => setOpen(false)}
          >
            {item.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
