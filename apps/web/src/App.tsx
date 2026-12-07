import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import Page from "./components/Page";
import AgentPage from "./agent/AgentPage";
import HistoryPage from "./agent/HistoryPage";
import DecisionsPage from "./decisions/DecisionsPage";
import { DEFAULT_PATH, MENU } from "./menu";
import OnboardingPage from "./onboarding/OnboardingPage";
import ProposalPage from "./proposals/ProposalPage";
import SimulationPage from "./simulation/SimulationPage";
import StockPage from "./stocks/StockPage";
import StocksPage from "./stocks/StocksPage";

/** 내용이 생긴 메뉴. 나머지는 제목만 있는 빈 페이지. */
const PAGES: Record<string, ReactNode> = {
  "/onboarding": <OnboardingPage />,
  "/stocks": <StocksPage />,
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
        {/* 내 에이전트 안 화면 (D40). 메뉴는 "내 에이전트"가 선택 상태 */}
        <Route path="/agent/proposals" element={<ProposalPage />} />
        <Route path="/agent/history" element={<HistoryPage />} />
        {/* 종목 화면. 메뉴는 "종목"이 선택 상태 */}
        <Route path="/stocks/:market/:code" element={<StockPage />} />
        {/* 옛 경로 (D22·D40) */}
        <Route path="/harness" element={<Navigate to="/agent" replace />} />
        <Route path="/proposals" element={<Navigate to="/agent/proposals" replace />} />
        <Route path="/versions" element={<Navigate to="/agent/history" replace />} />
      </Route>
      <Route path="*" element={<Navigate to={DEFAULT_PATH} replace />} />
    </Routes>
  );
}
