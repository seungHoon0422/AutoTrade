import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { putAutoApply } from "../api";
import Button from "../components/Button";
import Switch from "../components/Switch";
import { TEXT } from "./agentText";

/** 자동 적용 스위치 줄 (S5c.design 1·2절). 켤 때만 같은 줄 안에서 확인, 끌 때는 바로 저장.
 * 실패하면 스위치는 원래대로, 아래 실패 줄. 다시 시도는 스위치를 다시 누른다 */
export default function AutoApplyRow({
  enabled,
  onChange,
}: {
  enabled: boolean;
  onChange: (enabled: boolean) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const labelId = useId();
  const subId = useId();
  const confirmId = useId();
  const switchRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLParagraphElement>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    if (confirming) confirmRef.current?.focus();
  }, [confirming]);

  async function save(next: boolean) {
    setSaving(true);
    setFailed(false);
    try {
      const settings = await putAutoApply(next);
      if (!alive.current) return;
      onChange(settings.auto_apply);
      setConfirming(false);
    } catch {
      if (!alive.current) return;
      setConfirming(false);
      setFailed(true);
    } finally {
      if (alive.current) setSaving(false);
    }
  }

  function cancel() {
    setConfirming(false);
    switchRef.current?.focus();
  }

  function onSwitch() {
    setFailed(false);
    if (enabled) void save(false); // 끄기는 안전한 쪽이라 바로
    else if (confirming) cancel();
    else setConfirming(true);
  }

  function onConfirmKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape" && !saving) cancel();
  }

  return (
    <div className="auto-row">
      <div className="auto-row-main">
        <div className="auto-row-text">
          <p id={labelId} className="auto-row-label">
            {TEXT.autoApplyLabel}
          </p>
          <p id={subId} className="agent-note">
            {TEXT.autoApplySub}
          </p>
        </div>
        <Switch
          ref={switchRef}
          checked={enabled}
          busy={saving}
          aria-labelledby={labelId}
          aria-describedby={subId}
          onClick={onSwitch}
        />
      </div>
      {confirming && (
        <div role="group" aria-labelledby={confirmId} className="auto-confirm" onKeyDown={onConfirmKey}>
          <p id={confirmId} ref={confirmRef} tabIndex={-1} className="auto-confirm-text">
            {TEXT.autoApplyConfirm}
          </p>
          <div className="prop-buttons auto-confirm-buttons">
            <Button onClick={() => void save(true)} disabled={saving}>
              {TEXT.autoApplyOn}
            </Button>
            <Button variant="text" onClick={cancel} disabled={saving}>
              {TEXT.autoApplyCancel}
            </Button>
          </div>
        </div>
      )}
      {failed && (
        <p role="alert" className="auto-fail">
          {TEXT.autoApplyFailed}
        </p>
      )}
    </div>
  );
}
