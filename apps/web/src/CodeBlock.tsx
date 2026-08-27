import { type ReactNode, useMemo, useState } from "react";
import { PreviewModal } from "./preview/PreviewModal";
import { isFrontendCode } from "./preview/compileFrontend";

async function copyText(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    return false;
  }
}

export function CodeBlock({
  lang,
  text,
  streaming,
}: {
  lang: string;
  text: string;
  streaming?: boolean;
  markdownPreview?: ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const [open, setOpen] = useState(false);
  const frontend = useMemo(() => isFrontendCode(lang, text), [lang, text]);
  const label = lang.trim() || "code";
  const canOpen = frontend && !streaming && text.trim().length > 0;

  return (
    <div className="code-block">
      <div className="code-head">
        <span className="code-lang">{label}</span>
        <div className="code-head-actions">
          {canOpen ? (
            <button type="button" className="preview-btn" onClick={() => setOpen(true)}>
              Preview
            </button>
          ) : null}
          <button
            type="button"
            onClick={async () => {
              const ok = await copyText(text);
              if (!ok) return;
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1500);
            }}
          >
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>
      <pre>
        <code>{text}</code>
      </pre>
      {open ? <PreviewModal lang={label} text={text} onClose={() => setOpen(false)} /> : null}
    </div>
  );
}
