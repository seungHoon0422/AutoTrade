import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import Page from "./components/Page";
import { DEFAULT_PATH, MENU } from "./menu";
import OnboardingPage from "./onboarding/OnboardingPage";

/** 내용이 생긴 메뉴. 나머지는 제목만 있는 빈 페이지. */
const PAGES: Record<string, ReactNode> = {
  "/onboarding": <OnboardingPage />,
};

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        {MENU.map((item) => (
          <Route key={item.path} path={item.path} element={PAGES[item.path] ?? <Page title={item.label} />} />
        ))}
      </Route>
      <Route path="*" element={<Navigate to={DEFAULT_PATH} replace />} />
    </Routes>
  );
}
