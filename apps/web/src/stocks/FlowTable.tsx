/** 동향 표 공통 (S12f.design): 프로그램·공매도·신용·대차. 날짜 최신 위, 머리 고정, 넘치면 이 표만 가로 스크롤(날짜 열 고정).
 * 상승·하락색 없음(ink-900 + 부호). 합계·평균·요약 줄 없음. null 칸 "-", 당일 잠정은 날짜 옆 "잠정". */
import type { ReactNode } from "react";
import type { FlowRowBase } from "../api";
import Tooltip from "../components/Tooltip";
import { formatDate, formatEok } from "../format";
import { formatFlowShares, formatRate } from "./panelMath";
import { TEXT } from "./stockText";

export type CellKind = "net" | "shares" | "won" | "rate";

export interface FlowCol<R> {
  label: string;
  kind: CellKind;
  value: (row: R) => number | null;
  /** 열 폭 토큰 이름 접미사: num | mid | wide | rate */
  width: "num" | "mid" | "wide" | "rate";
}

/** 칸 글자: 순매수는 부호, 주식 수·금액은 부호 없이, 비율은 % 소수 2자리. 줄인 숫자는 전체 숫자 툴팁 */
export function FlowValue({ v, kind, mobile }: { v: number | null; kind: CellKind; mobile: boolean }): ReactNode {
  if (v === null) return "-";
  if (kind === "rate") return formatRate(v);
  if (kind === "won") return formatEok(v);
  const f = formatFlowShares(v, mobile, kind === "net");
  if (!f.full) return f.text;
  return (
    <Tooltip text={f.full}>
      <span tabIndex={0}>{f.text}</span>
    </Tooltip>
  );
}

export function FlowDate({ row, year }: { row: FlowRowBase; year: string }) {
  return (
    <>
      {formatDate(row.date, row.date.slice(0, 4) !== year)}
      {row.provisional && <span className="inv-prov"> {TEXT.provisional}</span>}
    </>
  );
}

interface FlowTableProps<R extends FlowRowBase> {
  caption: string;
  rows: R[];
  cols: FlowCol<R>[];
  mobile: boolean;
  year: string;
}

export default function FlowTable<R extends FlowRowBase>({ caption, rows, cols, mobile, year }: FlowTableProps<R>) {
  return (
    <div className="flow-scroll">
      <table className="flow-table">
        <caption className="sim-sr">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{TEXT.flowDate}</th>
            {cols.map((c) => (
              <th key={c.label} scope="col" className={`flow-col--${c.width}`}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.date}>
              <th scope="row">
                <FlowDate row={r} year={year} />
              </th>
              {cols.map((c) => (
                <td key={c.label}>
                  <FlowValue v={c.value(r)} kind={c.kind} mobile={mobile} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
