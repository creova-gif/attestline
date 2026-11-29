import type { OrgView } from "@/lib/types";

export default function MemberTable({ org }: { org: OrgView }) {
  if (org.sso_members.length === 0) {
    return null;
  }
  return (
    <>
      <p className="field-note">
        SSO members — GitHub identities that have signed in. Sign-in does
        not create an API key; members hold member-role sessions only.
      </p>
      {org.sso_members.map((member) => (
        <div className="req" key={member.subject}>
          <span className="rid">{member.subject}</span>
          <p>
            <span className="chip">sso</span>{" "}
            <span className="chip">member</span>
          </p>
          <p className="field-note">
            first seen {member.first_seen_at} · last seen{" "}
            {member.last_seen_at} · {member.sign_in_count} sign-in(s)
          </p>
        </div>
      ))}
    </>
  );
}
