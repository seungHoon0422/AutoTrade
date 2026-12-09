import Button from "./Button";
import "./ErrorLine.css";

interface ErrorLineProps {
  message: string;
  /** 둘 다 없으면 버튼 없는 줄 (다시 해도 안 풀리는 오류, L1e3) */
  retryLabel?: string;
  onRetry?: () => void;
  retrying?: boolean;
  className?: string;
}

/** 오류 문장 + "재시도". 빨강은 쓰지 않는다(--up은 숫자 전용). */
export default function ErrorLine({ message, retryLabel, onRetry, retrying = false, className }: ErrorLineProps) {
  return (
    <p role="alert" className={className ? `error-line ${className}` : "error-line"}>
      <span>{message}</span>
      {onRetry && retryLabel && (
        <Button variant="text" onClick={onRetry} disabled={retrying}>
          {retryLabel}
        </Button>
      )}
    </p>
  );
}
