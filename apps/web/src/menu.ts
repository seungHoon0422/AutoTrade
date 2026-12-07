/** 주 메뉴 정의 (D40). 탭·모바일 메뉴가 이 배열과 선택 판단 하나를 공유한다. */
export interface MenuItem {
  label: string;
  path: string;
  /** 이 메뉴가 선택되는 경로 앞부분. "/"는 정확히 일치할 때만 */
  match: readonly string[];
}

export const MENU: readonly MenuItem[] = [
  { label: "홈", path: "/", match: ["/"] },
  { label: "종목", path: "/stocks", match: ["/stocks"] },
  { label: "모의매매", path: "/simulation", match: ["/simulation", "/decisions"] },
  { label: "내 에이전트", path: "/agent", match: ["/agent"] },
];

/** 모르는 주소는 여기로 */
export const DEFAULT_PATH = "/";

/** 이 메뉴가 지금 경로에서 선택 상태인가 (성향 진단 /onboarding은 어느 메뉴도 아님) */
export function isSelected(item: MenuItem, pathname: string): boolean {
  return item.match.some((p) =>
    p === "/" ? pathname === "/" : pathname === p || pathname.startsWith(`${p}/`),
  );
}
