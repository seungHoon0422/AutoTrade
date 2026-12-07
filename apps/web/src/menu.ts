/** 주 메뉴 정의. 탭·모바일 메뉴·라우트가 이 배열 하나를 공유한다. */
export interface MenuItem {
  label: string;
  path: string;
}

export const MENU: readonly MenuItem[] = [
  { label: "성향 진단", path: "/onboarding" },
  { label: "내 에이전트", path: "/agent" },
  { label: "모의매매", path: "/simulation" },
  { label: "판단 기록", path: "/decisions" },
  { label: "변경 제안", path: "/proposals" },
  { label: "버전", path: "/versions" },
];

export const DEFAULT_PATH = MENU[0].path;
