import { useEffect, useRef, type ReactNode } from "react";
import "./Page.css";

/** 탭 제목: "{title} - autoTrade" (가운뎃점 금지, DESIGN.md 문구) */
export function usePageTitle(title: string) {
  useEffect(() => {
    document.title = `${title} - autoTrade`;
  }, [title]);
}

interface PageProps {
  /** document.title 용 */
  title: string;
  /** h1 문구. 기본값 title */
  heading?: string;
  /** "question"이면 767px 이하에서 20으로 줄인다 */
  headingSize?: "default" | "question";
  headingId?: string;
  /** 값이 바뀔 때마다(처음 포함) h1에 focus — 화면 읽기 프로그램용. 없으면 focus 이동 안 함 */
  focusKey?: string;
  /** true면 h1을 화면 읽기에만 남긴다 (홈: 보이면 쓸모없는 첫 줄) */
  headingHidden?: boolean;
  /** h1 위에 놓는 요소 (예: 진행 줄) */
  lead?: ReactNode;
  children?: ReactNode;
}

export default function Page({
  title,
  heading,
  headingSize = "default",
  headingId,
  focusKey,
  headingHidden = false,
  lead,
  children,
}: PageProps) {
  usePageTitle(title);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (focusKey !== undefined) headingRef.current?.focus();
  }, [focusKey]);

  let headingClass = headingSize === "question" ? "page-title page-title--question" : "page-title";
  if (headingHidden) headingClass += " page-title--hidden";

  return (
    <div className={headingHidden ? "page page--heading-hidden" : "page"}>
      {lead}
      <h1 ref={headingRef} id={headingId} className={headingClass} tabIndex={-1}>
        {heading ?? title}
      </h1>
      {children}
    </div>
  );
}
