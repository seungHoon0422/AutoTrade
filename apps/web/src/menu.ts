/** 주 메뉴 정의. 탭·모바일 메뉴·라우트가 이 배열 하나를 공유한다. */
export interface MenuItem {
  label: string;
  path: string;
}

export const MENU: readonly MenuItem[] = [
  { label: "성향 진단", path: "/onboarding" },
  { label: "종목", path: "/stocks" }, // D40 목표 자리(홈 다음). 나머지 순서는 S8
  { label: "내 에이전트", path: "/agent" },
  { label: "모의매매", path: "/simulation" },
  { label: "판단 기록", path: "/decisions" },
];

export const DEFAULT_PATH = MENU[0].path;
