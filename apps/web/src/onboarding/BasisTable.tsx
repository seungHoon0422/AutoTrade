import type { Agent, KeyValueKey } from "../api";
import { ADJ_UNIT, KEY_VALUES, PROFILE_FIELDS, TEXT } from "./onboardingText";

const MINUS = "−";

function formatAdj(adj: number): string {
  if (adj > 0) return `+${adj}${ADJ_UNIT}`;
  if (adj < 0) return `${MINUS}${Math.abs(adj)}${ADJ_UNIT}`;
  return `0${ADJ_UNIT}`;
}

/** values: 결과 열 값. 진단이 만든 버전 값을 넘겨야 기본 + 조정 = 결과가 맞는다. */
export default function BasisTable({ agent, values }: { agent: Agent; values: Record<KeyValueKey, number> }) {
  return (
    <table className="basis-table">
      <thead>
        <tr>
          <td />
          <th scope="col">{TEXT.basisHeaders.base}</th>
          <th scope="col">{TEXT.basisHeaders.adj}</th>
          <th scope="col">{TEXT.basisHeaders.result}</th>
        </tr>
      </thead>
      <tbody>
        {KEY_VALUES.map((kv) => {
          const b = agent.basis[kv.key];
          const source = b.by ? PROFILE_FIELDS.find((f) => f.key === b.by) : undefined;
          return (
            <tr key={kv.key}>
              <th scope="row">{kv.label}</th>
              <td>
                {b.base}
                {kv.unit}
              </td>
              <td>
                {source && b.adj !== 0 ? (
                  <>
                    <span className="basis-adj">{formatAdj(b.adj)}</span>
                    <span className="basis-source">
                      {source.label} {source.values[agent.profile[source.key]]}
                    </span>
                  </>
                ) : (
                  <span className="basis-none">{TEXT.none}</span>
                )}
              </td>
              <td className="basis-result">
                {values[kv.key]}
                {kv.unit}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
