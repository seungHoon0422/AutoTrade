import Logo from "./Logo";
import MobileMenu from "./MobileMenu";
import ModeBadge from "./ModeBadge";
import NavTabs from "./NavTabs";
import "./Header.css";

export default function Header({ wide = false }: { wide?: boolean }) {
  return (
    <header className="header">
      <div className={wide ? "container container--wide header-inner" : "container header-inner"}>
        <Logo />
        <NavTabs />
        <div className="header-end">
          <ModeBadge mode="paper" />
          <MobileMenu />
        </div>
      </div>
    </header>
  );
}
