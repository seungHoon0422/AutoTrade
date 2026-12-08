import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import AgentPage from "./agent/AgentPage";
import HistoryPage from "./agent/HistoryPage";
import DecisionsPage from "./decisions/DecisionsPage";
import HomePage from "./home/HomePage";
import { DEFAULT_PATH } from "./menu";
import OnboardingPage from "./onboarding/OnboardingPage";
import ProposalPage from "./proposals/ProposalPage";
import SimulationPage from "./simulation/SimulationPage";
import IndexPage from "./stocks/IndexPage";
import StockPage from "./stocks/StockPage";
import StocksPage from "./stocks/StocksPage";

/** 경로 (S8.spec "메뉴와 경로"). 선택 탭은 menu.ts의 isSelected가 정한다 */
export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/stocks" element={<StocksPage />} />
        <Route path="/stocks/index/:code" element={<IndexPage />} />
        <Route path="/stocks/:market/:code" element={<StockPage />} />
        {/* 모의매매 안: 하위 탭 "결과 / 판단 기록" */}
        <Route path="/simulation" element={<SimulationPage />} />
        <Route path="/decisions" element={<DecisionsPage />} />
        {/* 내 에이전트 안 (D40) */}
        <Route path="/agent" element={<AgentPage />} />
        <Route path="/agent/proposals" element={<ProposalPage />} />
        <Route path="/agent/history" element={<HistoryPage />} />
        {/* 성향 진단: 메뉴 밖 */}
        <Route path="/onboarding" element={<OnboardingPage />} />
        {/* 옛 경로 (D22·D40) */}
        <Route path="/harness" element={<Navigate to="/agent" replace />} />
        <Route path="/proposals" element={<Navigate to="/agent/proposals" replace />} />
        <Route path="/versions" element={<Navigate to="/agent/history" replace />} />
      </Route>
      <Route path="*" element={<Navigate to={DEFAULT_PATH} replace />} />
    </Routes>
  );
}
