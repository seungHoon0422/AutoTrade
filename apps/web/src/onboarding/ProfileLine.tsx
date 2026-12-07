import type { Profile } from "../api";
import { PROFILE_FIELDS } from "./onboardingText";

export default function ProfileLine({ profile }: { profile: Profile }) {
  return (
    <dl className="profile-line">
      {PROFILE_FIELDS.map((field) => (
        <div key={field.key} className="profile-item">
          <dt>{field.label}</dt>
          <dd>{field.values[profile[field.key]]}</dd>
        </div>
      ))}
    </dl>
  );
}
