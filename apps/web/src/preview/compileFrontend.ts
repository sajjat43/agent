import * as React from "react";
import { transform } from "sucrase";

export function isFrontendCode(lang: string, text: string): boolean {
  const lowered = lang.toLowerCase().trim();
  if (
    [
      "html",
      "htm",
      "css",
      "scss",
      "svg",
      "xml",
      "jsx",
      "tsx",
      "js",
      "javascript",
      "ts",
      "typescript",
      "react",
    ].includes(lowered)
  ) {
    return true;
  }
  const start = text.trimStart();
  if (/^<(!DOCTYPE|html|svg|body|div|section|main|style|button|header)\b/i.test(start)) return true;
  if (/from\s*['"]react(-native)?['"]/.test(text)) return true;
  return false;
}

export type PreviewKind = "html" | "svg" | "component";

export function classifyPreview(lang: string, text: string): PreviewKind {
  const lowered = lang.toLowerCase().trim();
  if (lowered === "svg" || /^\s*<svg[\s>]/i.test(text)) return "svg";
  if (lowered === "html" || lowered === "htm" || lowered === "css" || lowered === "scss") return "html";
  if (/^<(!DOCTYPE|html|body|div|section|main|style|button|header)\b/i.test(text.trimStart()) && !/from\s*['"]react/.test(text)) {
    return "html";
  }
  return "component";
}

export function wrapHtmlDocument(source: string): string {
  const trimmed = source.trim();
  if (/<!DOCTYPE html/i.test(trimmed) || /<html[\s>]/i.test(trimmed)) return trimmed;
  const cssOnly = (trimmed.includes("{") && trimmed.includes("}")) && !trimmed.includes("<");
  const body = cssOnly
    ? `<style>${trimmed}</style>
      <header class="demo-header">Header</header>
      <main>
        <button class="demo-btn">Button</button>
        <button class="demo-btn">Secondary</button>
      </main>`
    : trimmed;
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<style>
  html, body { margin: 0; background: #f6f7f9; color: #111; font-family: ui-sans-serif, system-ui, sans-serif; }
  body { padding: 24px; }
</style>
</head>
<body>${body}</body>
</html>`;
}

function stripImports(source: string): string {
  return source
    .replace(/^\s*import\s+[\s\S]*?from\s*['"][^'"]+['"];?\s*$/gm, "")
    .replace(/^\s*import\s+['"][^'"]+['"];?\s*$/gm, "")
    .replace(/^\s*export\s+default\s+/gm, "const __DefaultExport = ")
    .replace(/^\s*export\s+/gm, "");
}

function componentNames(source: string): string[] {
  const names = new Set<string>();
  const re = /(?:function|class|const|let|var)\s+([A-Z][A-Za-z0-9]*)/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(source))) names.add(match[1]);
  return [...names];
}

function rnPx(style: unknown): React.CSSProperties | undefined {
  if (!style) return undefined;
  if (Array.isArray(style)) {
    return Object.assign({}, ...style.map((item) => rnPx(item) || {}));
  }
  if (typeof style !== "object") return undefined;
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(style as Record<string, unknown>)) {
    if (typeof value === "number" && !["opacity", "flex", "flexGrow", "flexShrink", "zIndex", "fontWeight"].includes(key)) {
      out[key] = `${value}px`;
    } else {
      out[key] = value;
    }
  }
  return out as React.CSSProperties;
}

export function compileReactComponent(source: string): React.ComponentType {
  const stripped = stripImports(source);
  const transformed = transform(stripped, {
    transforms: ["jsx", "typescript"],
    jsxRuntime: "classic",
    production: true,
  }).code;

  const names = componentNames(stripped);
  const pick = ["__DefaultExport", "App", ...names].map((name) => `typeof ${name} !== "undefined" ? ${name} : `).join("") + "null";

  const factory = new Function(
    "React",
    "rnPx",
    `'use strict';
    const { useState, useEffect, useMemo, useRef, useCallback, useContext, Fragment } = React;
    function mergeProps(props) {
      const next = Object.assign({}, props || {});
      if (next.onPress && !next.onClick) next.onClick = next.onPress;
      if (next.style) next.style = rnPx(next.style);
      return next;
    }
    const View = (props) => React.createElement("div", mergeProps(props));
    const Text = (props) => React.createElement("span", mergeProps(props));
    const ScrollView = (props) => React.createElement("div", Object.assign(mergeProps(props), { style: Object.assign({ overflow: "auto", height: "100%" }, rnPx(props && props.style) || {}) }));
    const TouchableOpacity = (props) => React.createElement("button", Object.assign(mergeProps(props), { type: "button" }));
    const Pressable = TouchableOpacity;
    const TextInput = (props) => React.createElement("input", mergeProps(props));
    const Image = (props) => React.createElement("img", mergeProps(props));
    const StyleSheet = { create: (sheet) => sheet, flatten: rnPx };
    ${transformed}
    return ${pick};
    `,
  ) as (react: typeof React, styleFn: typeof rnPx) => React.ComponentType | null;

  const Comp = factory(React, rnPx);
  if (!Comp) {
    throw new Error("No React component found to preview. Export a component such as App or CounterComponent.");
  }
  return Comp;
}
