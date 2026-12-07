import type { Agent } from "../api";
import { KEY_VALUES } from "./onboardingText";

/** 핵심 값 3개. 숫자가 주인공 — 색은 ink-900만. */
export default function KeyValues({ values }: { values: Agent["key_values"] }) {
  return (
    <div className="key-values">
      {KEY_VALUES.map((kv) => (
        <div key={kv.key} className="kv">
          <span className="kv-label">{kv.label}</span>
          <span className="kv-num">
            <span className="kv-value">{values[kv.key]}</span>
            <span className="kv-unit">{kv.unit}</span>
          </span>
          <span className="kv-sub">{kv.sub}</span>
        </div>
      ))}
    </div>
  );
}
