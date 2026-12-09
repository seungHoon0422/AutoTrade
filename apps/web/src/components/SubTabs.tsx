import { NavLink } from "react-router-dom";
import "./SubTabs.css";

export interface SubTab {
  label: string;
  to: string;
}

/** 한 메뉴 안의 하위 탭 (S8: 모의매매 "결과 / 판단 기록"). 선택은 경로가 정확히 같을 때, 쿼리는 무시 (to에 ?run= 가능) */
export default function SubTabs({ label, items }: { label: string; items: readonly SubTab[] }) {
  return (
    <nav className="sub-tabs" aria-label={label}>
      {items.map((item) => (
        <NavLink key={item.to} to={item.to} end className="sub-tab">
          {item.label}
        </NavLink>
      ))}
    </nav>
  );
}

/** 모의매매 안 하위 탭 */
export const SIMULATION_TABS: readonly SubTab[] = [
  { label: "결과", to: "/simulation" },
  { label: "판단 기록", to: "/decisions" },
];

/** 해를 고른 실행이 있으면 두 탭 모두 그 실행으로 (L1e.design 18절). 없으면 지금 탭 그대로.
 *  선택 표시는 경로만 본다(NavLink end, 쿼리 무시) */
export function simulationTabs(runId: number | null): readonly SubTab[] {
  if (runId === null) return SIMULATION_TABS;
  return SIMULATION_TABS.map((t) => ({ ...t, to: `${t.to}?run=${runId}` }));
}
