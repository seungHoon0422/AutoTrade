import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { Agent } from "../api";
import Button from "../components/Button";
import BasisTable from "./BasisTable";
import KeyValues from "./KeyValues";
import ProfileLine from "./ProfileLine";
import { TEXT } from "./onboardingText";

/** UTC ISO → 브라우저 로컬 "YYYY.MM.DD HH:mm" */
function formatLocal(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}.${p(d.getMonth() + 1)}.${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** 결과 화면 본문 (h1은 Page가 그린다). */
export default function AgentResult({ agent }: { agent: Agent }) {
  // 숙련자는 근거를 펼친 상태로 시작. 토글 상태는 저장하지 않는다.
  const [open, setOpen] = useState(agent.profile.experience === "expert");
  const basisId = useId();

  return (
    <>
      <p className="result-time">
        <time dateTime={agent.created_at}>{formatLocal(agent.created_at)}</time> {TEXT.createdSuffix}
      </p>
      <ProfileLine profile={agent.profile} />
      <KeyValues values={agent.key_values} />
      <Button variant="text" aria-expanded={open} aria-controls={basisId} onClick={() => setOpen((v) => !v)}>
        {open ? TEXT.basisHide : TEXT.basisShow}
      </Button>
      <div id={basisId} hidden={!open}>
        <BasisTable agent={agent} />
      </div>
      <p className="result-link">
        <Link to="/harness">{TEXT.harnessLink}</Link>
      </p>
    </>
  );
}
