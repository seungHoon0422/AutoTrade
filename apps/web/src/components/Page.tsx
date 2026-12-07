import { useEffect } from "react";
import "./Page.css";

export default function Page({ title }: { title: string }) {
  useEffect(() => {
    document.title = `${title} · autoTrade`;
  }, [title]);

  return <h1 className="page-title">{title}</h1>;
}
