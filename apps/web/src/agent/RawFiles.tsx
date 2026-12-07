import { useId, useState } from "react";
import Button from "../components/Button";
import { RAW_FILES, TEXT } from "./agentText";

/** 원문 보기/접기 하나 + 파일 목록. 늘 접힌 채로 시작하고 상태는 저장하지 않는다. */
export default function RawFiles({ files }: { files: Record<string, string> }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  const known = RAW_FILES.filter((f) => f.key in files);
  const extra = Object.keys(files)
    .filter((key) => !RAW_FILES.some((f) => f.key === key))
    .map((key) => ({ key, name: key }));

  return (
    <div className="agent-raw-section">
      <Button variant="text" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen((v) => !v)}>
        {open ? TEXT.rawHide : TEXT.rawShow}
      </Button>
      <div id={panelId} className="agent-raw-list" hidden={!open}>
        {[...known, ...extra].map((f) => (
          <div key={f.key} className="agent-raw-file">
            <h3 className="agent-raw-name">{f.name}</h3>
            {/* .md는 글 문단이라 감싸고, yaml은 들여쓰기가 뜻이라 상자 안 가로 스크롤 */}
            <pre
              className={f.key.endsWith(".md") ? "agent-raw agent-raw--wrap" : "agent-raw"}
              tabIndex={0}
              aria-label={TEXT.rawLabel(f.name)}
            >
              {files[f.key]}
            </pre>
          </div>
        ))}
      </div>
    </div>
  );
}
