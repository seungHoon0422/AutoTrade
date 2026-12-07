/** 백엔드 API (Vite 프록시 /api → 127.0.0.1:8000). 실제 서버 값만 쓴다. */

export type Experience = "beginner" | "intermediate" | "expert";
export type Risk = "conservative" | "balanced" | "aggressive";
export type Market = "kr" | "us";

export interface Profile {
  experience: Experience;
  risk: Risk;
  market: Market;
}

export type KeyValueKey = "max_positions" | "position_size_pct" | "stop_loss_pct";

export interface Basis {
  base: number;
  adj: number;
  by: "experience" | "market" | null;
}

export interface Agent {
  version: number;
  created_at: string; // ISO8601 UTC
  profile: Profile;
  key_values: Record<KeyValueKey, number>;
  basis: Record<KeyValueKey, Basis>;
}

/** 에이전트가 고칠 수 없는 설정. guardrails/defaults.yaml 읽기 전용 (D21) */
export interface Locked {
  mode: "paper" | "live";
  /** 아직 없으면 null. 숫자 형식은 손실 한도를 만드는 스텝에서 정한다 */
  loss_limit: number | string | null;
}

/** 현재 버전 + 하네스 파일 원문 {경로: DB 저장 텍스트} + 잠긴 설정 (D19·D21) */
export interface Harness extends Agent {
  files: Record<string, string>;
  locked: Locked;
}

const TIMEOUT_MS = 8000;

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    return await fetch(path, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** 현재 버전. 미진단이면 null. fetch 예외·5xx·timeout은 throw. */
export async function getAgent(): Promise<Agent | null> {
  const res = await request("/api/agent");
  if (!res.ok) throw new Error(`GET /api/agent ${res.status}`);
  const data = (await res.json()) as { agent: Agent | null };
  return data.agent;
}

/** 현재 버전 + 파일 원문. 미진단이면 null. 오류 규칙은 getAgent와 같다. */
export async function getHarness(): Promise<Harness | null> {
  const res = await request("/api/agent/harness");
  if (!res.ok) throw new Error(`GET /api/agent/harness ${res.status}`);
  const data = (await res.json()) as { harness: Harness | null };
  return data.harness;
}

/** v1 생성. 201 → 응답 agent, 409(이미 있음) → GET으로 현재 agent. 그 밖은 throw. */
export async function postOnboarding(profile: Profile): Promise<Agent> {
  const res = await request("/api/onboarding", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
  if (res.status === 201) return ((await res.json()) as { agent: Agent }).agent;
  if (res.status === 409) {
    const agent = await getAgent();
    if (agent) return agent;
  }
  throw new Error(`POST /api/onboarding ${res.status}`);
}
