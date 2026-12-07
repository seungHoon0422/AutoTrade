import Button from "./Button";
import "./ErrorLine.css";

interface ErrorLineProps {
  message: string;
  retryLabel: string;
  onRetry: () => void;
  retrying?: boolean;
  className?: string;
}

/** 오류 문장 + "재시도". 빨강은 쓰지 않는다(--up은 숫자 전용). */
export default function ErrorLine({ message, retryLabel, onRetry, retrying = false, className }: ErrorLineProps) {
  return (
    <p role="alert" className={className ? `error-line ${className}` : "error-line"}>
      <span>{message}</span>
      <Button variant="text" onClick={onRetry} disabled={retrying}>
        {retryLabel}
      </Button>
    </p>
  );
}
