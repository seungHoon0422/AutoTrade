import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import Page from "./components/Page";
import AgentPage from "./agent/AgentPage";
import DecisionsPage from "./decisions/DecisionsPage";
import { DEFAULT_PATH, MENU } from "./menu";
import OnboardingPage from "./onboarding/OnboardingPage";
import SimulationPage from "./simulation/SimulationPage";

/** 내용이 생긴 메뉴. 나머지는 제목만 있는 빈 페이지. */
const PAGES: Record<string, ReactNode> = {
  "/onboarding": <OnboardingPage />,
  "/agent": <AgentPage />,
  "/simulation": <SimulationPage />,
  "/decisions": <DecisionsPage />,
};

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        {MENU.map((item) => (
          <Route key={item.path} path={item.path} element={PAGES[item.path] ?? <Page title={item.label} />} />
        ))}
        {/* 옛 경로 (D22) */}
        <Route path="/harness" element={<Navigate to="/agent" replace />} />
      </Route>
      <Route path="*" element={<Navigate to={DEFAULT_PATH} replace />} />
    </Routes>
  );
}
