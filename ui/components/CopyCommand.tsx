"use client";

import { useState } from "react";

export default function CopyCommand({ command }: { command: string }) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  return (
    <button
      type="button"
      className="mk-copy"
      onClick={() => void copy()}
      aria-label={copied ? "Copied" : `Copy command: ${command}`}
    >
      <span className="mk-copy-cmd">
        <span className="mk-copy-prompt">$</span> {command}
      </span>
      <span className="mk-copy-btn">{copied ? "copied" : "copy"}</span>
    </button>
  );
}
