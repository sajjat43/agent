import { Component, type ErrorInfo, type ReactNode, useEffect, useMemo } from "react";
import { createPortal } from "react-dom";
import {
  classifyPreview,
  compileReactComponent,
  wrapHtmlDocument,
} from "./compileFrontend";

class PreviewErrorBoundary extends Component<{ children: ReactNode }, { error: string | null }> {
  state = { error: null as string | null };

  static getDerivedStateFromError(error: Error) {
    return { error: error.message || String(error) };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.warn("Preview failed", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return <div className="preview-error">Preview failed: {this.state.error}</div>;
    }
    return this.props.children;
  }
}

function Stage({ lang, text }: { lang: string; text: string }) {
  const kind = classifyPreview(lang, text);
  const compiled = useMemo(() => {
    if (kind !== "component") return null;
    try {
      return { ok: true as const, Component: compileReactComponent(text) };
    } catch (error) {
      return { ok: false as const, message: error instanceof Error ? error.message : String(error) };
    }
  }, [kind, text]);

  if (kind === "svg") {
    return <div className="preview-svg" dangerouslySetInnerHTML={{ __html: text }} />;
  }
  if (kind === "html") {
    return (
      <iframe
        className="preview-frame"
        title="Frontend preview"
        sandbox="allow-scripts"
        srcDoc={wrapHtmlDocument(text)}
      />
    );
  }
  if (!compiled?.ok) {
    return <div className="preview-error">{compiled?.message || "Could not compile preview."}</div>;
  }
  const Preview = compiled.Component;
  return (
    <PreviewErrorBoundary key={text}>
      <div className="preview-stage">
        <Preview />
      </div>
    </PreviewErrorBoundary>
  );
}

export function PreviewModal({
  lang,
  text,
  onClose,
}: {
  lang: string;
  text: string;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [onClose]);

  return createPortal(
    <div className="preview-overlay" role="dialog" aria-modal="true" aria-label="Frontend preview">
      <button className="preview-scrim" type="button" aria-label="Close preview" onClick={onClose} />
      <div className="preview-dialog">
        <header className="preview-dialog-head">
          <div>
            <strong>Preview</strong>
            <span>{lang || "frontend"}</span>
          </div>
          <button type="button" className="preview-close" onClick={onClose}>
            Close
          </button>
        </header>
        <div className="preview-dialog-body">
          <Stage lang={lang} text={text} />
        </div>
      </div>
    </div>,
    document.body,
  );
}
