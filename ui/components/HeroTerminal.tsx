"use client";

import { useEffect, useRef, useState } from "react";

type Segment = { text: string; tone?: "dim" | "signal" | "amber" | "red" | "paper" };
type Line = { prompt?: string; segments: Segment[] };

const LINES: Line[] = [
  {
    prompt: "$",
    segments: [{ text: "attestline audit ./PROJECT_SPEC.md", tone: "dim" }],
  },
  {
    segments: [{ text: "scanning index a1b2c3d · 1,204 files", tone: "dim" }],
  },
  {
    segments: [
      { text: "✓ REQ-001 verified", tone: "signal" },
      { text: " src/models.py:12", tone: "dim" },
    ],
  },
  {
    segments: [
      { text: "~ REQ-002 drift", tone: "amber" },
      { text: " :18 → :21", tone: "dim" },
    ],
  },
  {
    segments: [
      { text: "✗ REQ-003 fabricated", tone: "red" },
      { text: " no such field", tone: "dim" },
    ],
  },
  {
    segments: [
      { text: "alignment ", tone: "paper" },
      { text: "76/100", tone: "amber" },
      { text: " · 1 blocking finding", tone: "paper" },
    ],
  },
];

const TONE_CLASS: Record<NonNullable<Segment["tone"]>, string> = {
  dim: "mk-term-dim",
  signal: "mk-term-signal",
  amber: "mk-term-amber",
  red: "mk-term-red",
  paper: "mk-term-paper",
};

export default function HeroTerminal() {
  const [visibleLines, setVisibleLines] = useState(0);
  const [charCount, setCharCount] = useState(0);
  const done = useRef(false);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setVisibleLines(LINES.length);
      setCharCount(-1); // -1 renders full lines
      done.current = true;
      return;
    }
    let line = 0;
    let char = 0;
    let cancelled = false;
    const timers: ReturnType<typeof setTimeout>[] = [];

    const tick = () => {
      if (cancelled || done.current) return;
      const current = LINES[line];
      const total = current.segments.reduce((n, s) => n + s.text.length, 0);
      char += 1;
      if (char >= total) {
        line += 1;
        char = 0;
        setVisibleLines(line);
        setCharCount(0);
        if (line >= LINES.length) {
          done.current = true;
          return;
        }
        timers.push(setTimeout(tick, 260));
        return;
      }
      setCharCount(char);
      timers.push(setTimeout(tick, 18));
    };

    timers.push(setTimeout(tick, 500));
    return () => {
      cancelled = true;
      timers.forEach(clearTimeout);
    };
  }, []);

  const full = charCount === -1;
  const ariaLabel =
    "Attestline audit output showing verified, drifted, and fabricated requirements";

  return (
    <>
      <div className="mk-term mk-term-anim" role="img" aria-label={ariaLabel}>
      {LINES.slice(0, visibleLines).map((line, i) => {
        const isLast = i === visibleLines - 1 && !done.current;
        const total = line.segments.reduce((n, s) => n + s.text.length, 0);
        let remaining = isLast && !full ? charCount : total;
        return (
          <div className="mk-term-line" key={i}>
            {line.prompt ? (
              <span className="mk-term-prompt">{line.prompt}</span>
            ) : null}
            {line.segments.map((seg, j) => {
              const take = Math.min(remaining, seg.text.length);
              remaining -= take;
              const text =
                isLast && !full ? seg.text.slice(0, Math.max(0, take)) : seg.text;
              if (!text) return null;
              return (
                <span key={j} className={TONE_CLASS[seg.tone ?? "dim"]}>
                  {text}
                </span>
              );
            })}
            {isLast && !full ? <span className="mk-term-caret" /> : null}
          </div>
        );
      })}
      {done.current ? <span className="mk-term-caret" /> : null}
      </div>
      <noscript>
        <style>{`.mk-term-anim{display:none}`}</style>
        <div className="mk-term" role="img" aria-label={ariaLabel}>
          {LINES.map((line, i) => (
            <div className="mk-term-line" key={i}>
              {line.prompt ? (
                <span className="mk-term-prompt">{line.prompt}</span>
              ) : null}
              {line.segments.map((seg, j) => (
                <span key={j} className={TONE_CLASS[seg.tone ?? "dim"]}>
                  {seg.text}
                </span>
              ))}
            </div>
          ))}
        </div>
      </noscript>
    </>
  );
}
