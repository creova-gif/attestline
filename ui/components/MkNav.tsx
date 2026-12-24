import Link from "next/link";

export const GITHUB = "https://github.com/creova-gif/attestline";

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

const LINKS = [
  { href: "/docs", label: "Docs" },
  { href: "/changelog", label: "Changelog" },
  { href: "/compare", label: "Compare" },
  { href: "/security", label: "Security" },
  { href: "/enterprise", label: "Enterprise" },
];

export default function MkNav() {
  return (
    <header className="mk-nav">
      <Link href="/" className="mk-brand" aria-label="Attestline home">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={`${BASE}/brand/attestline-lockup-horizontal.svg`}
          alt="Attestline"
          width={111}
          height={18}
        />
      </Link>
      <nav className="mk-nav-links" aria-label="Marketing">
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href}>
            {l.label}
          </Link>
        ))}
        <a href={GITHUB}>GitHub</a>
      </nav>
      <details className="mk-nav-menu">
        <summary>Menu</summary>
        <nav className="mk-nav-menu-links" aria-label="Marketing">
          {LINKS.map((l) => (
            <Link key={l.href} href={l.href}>
              {l.label}
            </Link>
          ))}
          <a href={GITHUB}>GitHub</a>
        </nav>
      </details>
      <Link className="mk-btn mk-btn-signal" href="/#install">
        Install
      </Link>
    </header>
  );
}
