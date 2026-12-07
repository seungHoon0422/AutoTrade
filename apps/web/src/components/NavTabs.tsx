import { Link, useLocation } from "react-router-dom";
import { isSelected, MENU } from "../menu";

export default function NavTabs() {
  const { pathname } = useLocation();
  return (
    <nav className="nav-tabs" aria-label="주 메뉴">
      {MENU.map((item) => (
        <Link
          key={item.path}
          to={item.path}
          className="nav-tab"
          aria-current={isSelected(item, pathname) ? "page" : undefined}
        >
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
