import type { ButtonHTMLAttributes } from "react";
import "./Button.css";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "text";
  /** text 변형 글자색: blue(행동) / muted(ink-500, 예: "이전") */
  tone?: "blue" | "muted";
}

export default function Button({
  variant = "primary",
  tone = "blue",
  className,
  type = "button",
  ...rest
}: ButtonProps) {
  const classes = ["btn", `btn--${variant}`];
  if (variant === "text") classes.push(`btn--${tone}`);
  if (className) classes.push(className);
  return <button type={type} className={classes.join(" ")} {...rest} />;
}
