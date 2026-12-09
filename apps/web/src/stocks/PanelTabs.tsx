/** 상세 오른쪽 패널 탭 (S12.design e·f·g 공통): 일별 시세 / 호가 / 동향 / 섹터. SubTabs 모양, 주소 ?panel= (기본값이면 생략).
 * 다른 주소 값(기간·봉·모양)은 그대로 두고 panel만 바꾼다(replace). 고른 탭 내용만 화면에 있다 → 안 보이는 탭은 부르지 않음 */
import { Link, useLocation } from "react-router-dom";
import "../components/SubTabs.css";
import type { PanelTab } from "./panelMath";
import { TEXT } from "./stockText";

const LABEL: Record<PanelTab, string> = {
  daily: TEXT.tabDaily,
  book: TEXT.tabBook,
  flow: TEXT.tabFlow,
  sector: TEXT.tabSector,
};

/** panel 값만 바꾼 주소 검색 글자 */
export function panelSearch(search: string, tab: PanelTab): string {
  const p = new URLSearchParams(search);
  if (tab === "daily") p.delete("panel");
  else p.set("panel", tab);
  const s = p.toString();
  return s ? `?${s}` : "";
}

export default function PanelTabs({ tabs, current }: { tabs: readonly PanelTab[]; current: PanelTab }) {
  const location = useLocation();
  return (
    <nav className="sub-tabs panel-tabs" aria-label={TEXT.panelTabs}>
      {tabs.map((t) => (
        <Link
          key={t}
          to={{ pathname: location.pathname, search: panelSearch(location.search, t) }}
          replace
          preventScrollReset
          className="sub-tab"
          aria-current={t === current ? "page" : undefined}
        >
          {LABEL[t]}
        </Link>
      ))}
    </nav>
  );
}
