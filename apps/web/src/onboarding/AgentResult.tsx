import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { Agent } from "../api";
import Button from "../components/Button";
import { formatLocal } from "../format";
import { RUN_NOW_PATH } from "../simulation/simText";
import BasisTable from "./BasisTable";
import KeyValues from "./KeyValues";
import ProfileLine from "./ProfileLine";
import { TEXT } from "./onboardingText";

/** 결과 화면 본문 (h1은 Page가 그린다). firstRun: 아직 한 번도 돌리지 않았으면 "돌려 보기" 주 버튼 */
export default function AgentResult({ agent, firstRun = false }: { agent: Agent; firstRun?: boolean }) {
  // 숙련자는 근거를 펼친 상태로 시작. 토글 상태는 저장하지 않는다.
  const [open, setOpen] = useState(agent.profile.experience === "expert");
  const basisId = useId();
  // 진단이 만든 버전 기준으로 그린다. 그 뒤 승인으로 바뀐 값은 내 에이전트에서 본다.
  const diag = agent.diagnosis ?? agent;
  const changedSince = diag.version !== agent.version;

  return (
    <>
      <p className="result-time">
        <time dateTime={diag.created_at}>{formatLocal(diag.created_at)}</time>에 만들었어요
      </p>
      <ProfileLine profile={agent.profile} />
      <KeyValues values={diag.key_values} />
      <Button variant="text" aria-expanded={open} aria-controls={basisId} onClick={() => setOpen((v) => !v)}>
        {open ? TEXT.basisHide : TEXT.basisShow}
      </Button>
      <div id={basisId} hidden={!open}>
        <BasisTable agent={agent} values={diag.key_values} />
        {changedSince && (
          <p className="basis-later">{TEXT.changedSince}</p>
        )}
      </div>
      <div className="result-next">
        {firstRun && (
          <Link to={RUN_NOW_PATH} className="btn btn--primary">
            {TEXT.run}
          </Link>
        )}
        <p className="result-link">
          <Link to="/agent">{TEXT.agentLink}</Link>
        </p>
      </div>
    </>
  );
}
