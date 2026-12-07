import { useCallback, useEffect, useId, useRef, useState } from "react";
import { getAgent, getLatestRun, postOnboarding, type Agent, type Profile } from "../api";
import Button from "../components/Button";
import ChoiceList from "../components/ChoiceList";
import ErrorLine from "../components/ErrorLine";
import Page, { usePageTitle } from "../components/Page";
import StepProgress from "../components/StepProgress";
import AgentResult from "./AgentResult";
import { QUESTIONS, TEXT } from "./onboardingText";
import "./onboarding.css";

/** 1·2번 문항: 고른 뒤 다음 문항으로 넘어가기까지 */
const ADVANCE_MS = 150;
/** 처음 불러오기: 이 시간 전에는 main을 비워 둔다(깜빡임 방지) */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "question" | "result";

/** 아직 한 번도 안 돌렸나. 부가 정보라 실패하면 false(버튼만 숨김) */
function noRunYet(): Promise<boolean> {
  return getLatestRun()
    .then((r) => r.run === null)
    .catch(() => false);
}

export default function OnboardingPage() {
  usePageTitle(TEXT.pageTitle);

  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<Partial<Profile>>({});
  const [submitting, setSubmitting] = useState(false);
  const [postError, setPostError] = useState(false);
  const [agent, setAgent] = useState<Agent | null>(null);
  /** 아직 한 번도 안 돌렸나: "돌려 보기" 판단용. 부가 정보라 실패하면 버튼만 숨긴다 */
  const [firstRun, setFirstRun] = useState(false);

  const alive = useRef(true);
  const advancing = useRef(false);
  const advanceTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const headingId = useId();

  const load = useCallback(async () => {
    try {
      // 결과를 보이기 전에 함께 받아 버튼이 늦게 끼어들지 않게
      const [current, none] = await Promise.all([getAgent(), noRunYet()]);
      if (!alive.current) return;
      if (current) {
        setFirstRun(none);
        setAgent(current);
        setPhase("result");
      } else {
        setPhase("question");
      }
    } catch {
      if (alive.current) setPhase("error");
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    void load();
    return () => {
      alive.current = false;
      clearTimeout(timer);
      clearTimeout(advanceTimer.current);
      advancing.current = false;
    };
  }, [load]);

  async function retryLoad() {
    setRetrying(true);
    await load();
    if (alive.current) setRetrying(false);
  }

  function choose(value: string) {
    if (advancing.current || submitting) return;
    const { field } = QUESTIONS[step];
    setAnswers((prev) => ({ ...prev, [field]: value }));
    if (step < QUESTIONS.length - 1) {
      advancing.current = true; // 150ms 동안 들어오는 클릭은 무시
      advanceTimer.current = setTimeout(() => {
        advancing.current = false;
        setStep((s) => s + 1);
      }, ADVANCE_MS);
    }
  }

  function goBack() {
    if (advancing.current || submitting || step === 0) return;
    setPostError(false);
    setStep((s) => s - 1);
  }

  async function submit() {
    const { experience, risk, market } = answers;
    if (!experience || !risk || !market || submitting) return;
    setSubmitting(true);
    setPostError(false);
    try {
      const created = await postOnboarding({ experience, risk, market });
      if (!alive.current) return;
      const none = await noRunYet();
      if (!alive.current) return;
      setFirstRun(none);
      setAgent(created);
      setPhase("result");
    } catch {
      if (alive.current) setPostError(true); // 답은 유지
    } finally {
      if (alive.current) setSubmitting(false);
    }
  }

  if (phase === "loading") {
    if (!showLoading) return null;
    return (
      <div className="onb-col onb-col--form">
        <Page title={TEXT.pageTitle} focusKey="loading">
          <p className="onb-status onb-loading">{TEXT.loading}</p>
        </Page>
      </div>
    );
  }

  if (phase === "error") {
    return (
      <div className="onb-col onb-col--form">
        <Page title={TEXT.pageTitle} focusKey="error">
          <ErrorLine
            className="onb-status"
            message={TEXT.error}
            retryLabel={TEXT.retry}
            onRetry={retryLoad}
            retrying={retrying}
          />
        </Page>
      </div>
    );
  }

  if (phase === "result" && agent) {
    return (
      <div className="onb-col onb-col--result">
        <Page title={TEXT.pageTitle} heading={TEXT.resultHeading} focusKey="result">
          <AgentResult agent={agent} firstRun={firstRun} />
        </Page>
      </div>
    );
  }

  const question = QUESTIONS[step];
  const isLast = step === QUESTIONS.length - 1;

  return (
    <div className="onb-col onb-col--form">
      <Page
        title={TEXT.pageTitle}
        heading={question.heading}
        headingSize="question"
        headingId={headingId}
        focusKey={`question-${step}`}
        lead={
          <StepProgress
            current={step}
            total={QUESTIONS.length}
            backLabel={TEXT.back}
            onBack={goBack}
            backDisabled={submitting}
          />
        }
      >
        <div className="onb-choices">
          <ChoiceList
            labelledBy={headingId}
            choices={question.choices}
            value={answers[question.field]}
            onSelect={choose}
            locked={submitting}
          />
        </div>
        {isLast && (
          <>
            <Button
              className="onb-submit"
              onClick={submit}
              disabled={!answers.market || submitting}
              aria-busy={submitting || undefined}
            >
              {submitting ? TEXT.submitting : TEXT.submit}
            </Button>
            {postError && (
              <ErrorLine className="onb-post-error" message={TEXT.error} retryLabel={TEXT.retry} onRetry={submit} />
            )}
          </>
        )}
      </Page>
    </div>
  );
}
