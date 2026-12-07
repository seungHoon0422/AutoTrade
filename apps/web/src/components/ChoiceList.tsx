import "./ChoiceList.css";

export interface Choice<T extends string> {
  value: T;
  label: string;
}

interface ChoiceListProps<T extends string> {
  labelledBy: string;
  choices: readonly Choice<T>[];
  value: T | undefined;
  onSelect: (value: T) => void;
  /** 잠금(생성 중): 글자 ink-500, 클릭 무시 */
  locked?: boolean;
}

export default function ChoiceList<T extends string>({
  labelledBy,
  choices,
  value,
  onSelect,
  locked = false,
}: ChoiceListProps<T>) {
  return (
    <div role="radiogroup" aria-labelledby={labelledBy} className="choice-list">
      {choices.map((choice) => (
        <button
          key={choice.value}
          type="button"
          role="radio"
          aria-checked={choice.value === value}
          aria-disabled={locked || undefined}
          className="choice"
          onClick={() => {
            if (!locked) onSelect(choice.value);
          }}
        >
          {choice.label}
        </button>
      ))}
    </div>
  );
}
