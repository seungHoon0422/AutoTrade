import { NavLink } from "react-router-dom";
import { MENU } from "../menu";

export default function NavTabs() {
  return (
    <nav className="nav-tabs" aria-label="주 메뉴">
      {MENU.map((item) => (
        <NavLink key={item.path} to={item.path} className="nav-tab">
          {item.label}
        </NavLink>
      ))}
    </nav>
  );
}
