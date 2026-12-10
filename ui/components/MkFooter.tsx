import Link from "next/link";
import { GITHUB } from "@/components/MkNav";

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

export default function MkFooter() {
  return (
    <footer className="mk-footer">
      <div className="mk-footer-brand">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={`${BASE}/brand/attestline-lockup-horizontal.svg`}
          alt="Attestline"
          width={100}
          height={16}
        />
        <span className="mk-footer-copy">© creova-gif</span>
      </div>
      <nav className="mk-footer-links" aria-label="Footer">
        <Link href="/docs">Docs</Link>
        <Link href="/changelog">Changelog</Link>
        <Link href="/compare">Compare</Link>
        <Link href="/security">Security</Link>
        <Link href="/enterprise">Enterprise</Link>
        <a href={GITHUB}>GitHub</a>
        <a href={`${GITHUB}/issues`}>Issues</a>
      </nav>
      <span className="mk-footer-note mono">built deterministically · no trackers</span>
    </footer>
  );
}
