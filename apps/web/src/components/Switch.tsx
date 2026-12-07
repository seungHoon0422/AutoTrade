import { forwardRef, type ButtonHTMLAttributes } from "react";
import "./Switch.css";

interface SwitchProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "role" | "type"> {
  checked: boolean;
  /** 저장 중: 누를 수 없고, 손잡이는 바뀔 쪽으로 미리 옮기지 않는다 */
  busy?: boolean;
}

/** 켜고 끄는 스위치 하나. 상태 글자 없이 트랙 색과 aria-checked로 (S5c.design 1절). 이름은 aria-labelledby로 */
const Switch = forwardRef<HTMLButtonElement, SwitchProps>(function Switch(
  { checked, busy = false, disabled, className, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      role="switch"
      aria-checked={checked}
      aria-busy={busy || undefined}
      disabled={disabled || busy}
      className={className ? `switch ${className}` : "switch"}
      {...rest}
    >
      <span className="switch-track" aria-hidden="true">
        <span className="switch-knob" />
      </span>
    </button>
  );
});

export default Switch;
