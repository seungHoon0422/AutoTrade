import { Outlet, useLocation } from "react-router-dom";
import Header from "./Header";

/** 종목 화면(/stocks, /stocks/*)만 넓은 열 (S10b.design 0절). 다른 메뉴는 1080 그대로 */
export default function AppShell() {
  const wide = useLocation().pathname.startsWith("/stocks");
  return (
    <>
      <Header wide={wide} />
      <main className={wide ? "container container--wide" : "container"}>
        <Outlet />
      </main>
    </>
  );
}
