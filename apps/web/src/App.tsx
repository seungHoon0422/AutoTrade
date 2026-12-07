import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import Page from "./components/Page";
import { DEFAULT_PATH, MENU } from "./menu";

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        {MENU.map((item) => (
          <Route key={item.path} path={item.path} element={<Page title={item.label} />} />
        ))}
      </Route>
      <Route path="*" element={<Navigate to={DEFAULT_PATH} replace />} />
    </Routes>
  );
}
