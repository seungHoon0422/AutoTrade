import { useEffect, useRef, type ReactElement, type ReactNode } from "react";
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
  /** "question"이면 767px 이하에서 20으로 줄인다. "small"이면 늘 20(종목 상세 넓은 머리, S10c) */
  headingSize?: "default" | "question" | "small";
  headingId?: string;
  /** 값이 바뀔 때마다(처음 포함) h1에 focus — 화면 읽기 프로그램용. 없으면 focus 이동 안 함 */
  focusKey?: string;
  /** true면 h1을 화면 읽기에만 남긴다 (홈: 보이면 쓸모없는 첫 줄) */
  headingHidden?: boolean;
  /** h1 위에 놓는 요소 (예: 진행 줄) */
  lead?: ReactNode;
  /** h1을 다른 요소와 한 줄에 둘 때: h1을 받아 감싼 것을 돌려준다(종목 메인 h1 + 검색, 종목 상세 머리) */
  renderHeading?: (h1: ReactElement) => ReactNode;
  /** .page에 더 붙일 클래스 (종목 메인 화면 높이 맞춤, S12a) */
  className?: string;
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
  renderHeading,
  className,
  children,
}: PageProps) {
  usePageTitle(title);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (focusKey !== undefined) headingRef.current?.focus();
  }, [focusKey]);

  let headingClass = headingSize === "default" ? "page-title" : `page-title page-title--${headingSize}`;
  if (headingHidden) headingClass += " page-title--hidden";

  const h1 = (
    <h1 ref={headingRef} id={headingId} className={headingClass} tabIndex={-1}>
      {heading ?? title}
    </h1>
  );
  return (
    <div className={`${headingHidden ? "page page--heading-hidden" : "page"}${className ? ` ${className}` : ""}`}>
      {lead}
      {renderHeading ? renderHeading(h1) : h1}
      {children}
    </div>
  );
}
