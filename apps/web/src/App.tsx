import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ChatMessage,
  Conversation,
  Health,
  ToolTrace,
  createConversation,
  deleteConversation,
  getConversation,
  getHealth,
  ingestVault,
  listConversations,
  sendMessage,
  speak,
  uploadDocument,
} from "./api";
import { Markdown } from "./Markdown";

function groupLabel(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Chats";
  const now = new Date();
  const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diff = start(now) - start(date);
  if (diff === 0) return "Today";
  if (diff === 86400000) return "Yesterday";
  if (diff < 7 * 86400000) return "Previous 7 days";
  return "Older";
}

const MODEL_KEY = "agent.selectedModel";
const PLAYBOOK_KEY = "agent.playbooks";

function isChatModel(name: string): boolean {
  const lowered = name.toLowerCase();
  return !lowered.includes("embed") && !lowered.includes("whisper");
}

function chatModelList(health: Health | null): string[] {
  const listed = health?.llm.chat_models?.length
    ? health.llm.chat_models
    : (health?.llm.models ?? []).filter(isChatModel);
  return listed;
}

function readStoredModel(): string {
  try {
    return localStorage.getItem(MODEL_KEY) || "";
  } catch {
    return "";
  }
}

function readStoredPlaybooks(): string[] {
  try {
    const raw = localStorage.getItem(PLAYBOOK_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

type PendingImage = {
  id: string;
  name: string;
  mime: string;
  data: string;
  dataUrl: string;
};

const MAX_CHAT_IMAGES = 4;
const MAX_CHAT_IMAGE_BYTES = 8 * 1024 * 1024;

function fileToPending(file: File): Promise<PendingImage> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      const comma = dataUrl.indexOf(",");
      resolve({
        id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(16).slice(2)}`,
        name: file.name || "image.png",
        mime: file.type || "image/png",
        data: comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl,
        dataUrl,
      });
    };
    reader.onerror = () => reject(reader.error || new Error("Could not read image."));
    reader.readAsDataURL(file);
  });
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window === "undefined" ? true : window.innerWidth > 860,
  );
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [selectedModel, setSelectedModel] = useState(readStoredModel);
  const selectedModelRef = useRef(selectedModel);
  selectedModelRef.current = selectedModel;
  const [activePlaybooks, setActivePlaybooks] = useState(readStoredPlaybooks);
  const activePlaybooksRef = useRef(activePlaybooks);
  activePlaybooksRef.current = activePlaybooks;
  const fileInput = useRef<HTMLInputElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const [pendingImages, setPendingImages] = useState<PendingImage[]>([]);

  const llmReady = Boolean(health?.llm.reachable && health.llm.model);
  const setupMessage =
    health && !llmReady
      ? health.llm.error || "Start Ollama and pull a model to chat."
      : null;
  const docs = health?.capabilities?.documents ?? 0;
  const models = useMemo(() => chatModelList(health), [health]);
  const playbookCatalog = health?.capabilities?.playbooks ?? [];

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter(
      (item) =>
        item.title.toLowerCase().includes(q) || item.preview.toLowerCase().includes(q),
    );
  }, [conversations, query]);

  const grouped = useMemo(() => {
    const buckets: { label: string; items: Conversation[] }[] = [];
    for (const item of filtered) {
      const label = groupLabel(item.updated_at || item.created_at);
      const last = buckets[buckets.length - 1];
      if (last && last.label === label) last.items.push(item);
      else buckets.push({ label, items: [item] });
    }
    return buckets;
  }, [filtered]);

  const refreshHealth = useCallback(async () => {
    const next = await getHealth();
    setHealth(next);
    return next;
  }, []);

  const refreshList = useCallback(async () => {
    const rows = await listConversations();
    setConversations(rows);
    return rows;
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [, rows] = await Promise.all([refreshHealth(), refreshList()]);
        if (cancelled) return;
        if (rows.length) setActiveId(rows[0].id);
      } catch (err) {
        if (!cancelled) {
          setBootError(err instanceof Error ? err.message : "Could not reach the API.");
        }
      }
    })();
    const timer = window.setInterval(() => {
      refreshHealth().catch(() => undefined);
    }, 8000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [refreshHealth, refreshList]);

  useEffect(() => {
    if (!activeId) {
      setMessages([]);
      return;
    }
    let cancelled = false;
    getConversation(activeId)
      .then((detail) => {
        if (!cancelled) setMessages(detail.messages);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load conversation.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeId]);

  useEffect(() => {
    const node = scroller.current;
    if (!node) return;
    node.scrollTo({ top: node.scrollHeight, behavior: busy ? "auto" : "smooth" });
  }, [messages, busy]);

  useEffect(() => {
    const node = textarea.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(node.scrollHeight, 200)}px`;
  }, [draft]);

  useEffect(() => {
    if (!models.length) return;
    setSelectedModel((current: string) => {
      if (current && models.includes(current)) return current;
      const stem = current.replace(/:latest$/, "");
      const match = models.find((name) => name.replace(/:latest$/, "") === stem);
      if (match) return match;
      if (health?.llm.model && models.includes(health.llm.model)) return health.llm.model;
      return models[0];
    });
  }, [models, health?.llm.model]);

  useEffect(() => {
    if (!selectedModel) return;
    try {
      localStorage.setItem(MODEL_KEY, selectedModel);
    } catch {
      /* ignore */
    }
  }, [selectedModel]);

  useEffect(() => {
    const allowed = new Set(playbookCatalog.map((item) => item.id));
    if (!allowed.size) return;
    setActivePlaybooks((current) => current.filter((id) => allowed.has(id)));
  }, [playbookCatalog]);

  useEffect(() => {
    try {
      localStorage.setItem(PLAYBOOK_KEY, JSON.stringify(activePlaybooks));
    } catch {
      /* ignore */
    }
  }, [activePlaybooks]);

  async function onNewChat() {
    const created = await createConversation();
    setConversations((current) => [created, ...current]);
    setActiveId(created.id);
    setMessages([]);
    setPendingImages([]);
    setError(null);
    closeMobileSidebar();
    textarea.current?.focus();
  }

  function closeMobileSidebar() {
    if (window.matchMedia("(max-width: 860px)").matches) {
      setSidebarOpen(false);
    }
  }

  async function onDelete(id: string) {
    await deleteConversation(id);
    const rows = await refreshList();
    if (activeId === id) setActiveId(rows[0]?.id ?? null);
  }

  function appendTool(trace: ToolTrace) {
    setMessages((current) => {
      const next = [...current];
      const last = next[next.length - 1];
      if (!last || last.role !== "assistant") return current;
      next[next.length - 1] = { ...last, tools: [...(last.tools || []), trace] };
      return next;
    });
  }

  async function submitText(text: string, images: PendingImage[] = pendingImages) {
    const trimmed = text.trim();
    if ((!trimmed && images.length === 0) || busy) return;

    let conversationId = activeId;
    if (!conversationId) {
      const created = await createConversation();
      setConversations((current) => [created, ...current]);
      conversationId = created.id;
      setActiveId(created.id);
    }

    setDraft("");
    setPendingImages([]);
    setBusy(true);
    setError(null);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await sendMessage(
        conversationId,
        trimmed,
        {
          onUser(message, title) {
            setMessages((current) => [...current, message]);
            setConversations((current) =>
              current.map((item) =>
                item.id === conversationId
                  ? { ...item, title, preview: trimmed.slice(0, 80), updated_at: message.created_at }
                  : item,
              ),
            );
          },
          onAssistantStart(id) {
            setMessages((current) => [
              ...current,
              {
                id,
                role: "assistant",
                content: "",
                created_at: new Date().toISOString(),
                tools: [],
              },
            ]);
          },
          onTool(trace) {
            appendTool(trace);
          },
          onToken(token) {
            setMessages((current) => {
              const next = [...current];
              const last = next[next.length - 1];
              if (!last || last.role !== "assistant") return current;
              next[next.length - 1] = { ...last, content: last.content + token };
              return next;
            });
          },
          onDone(_content, model) {
            setMessages((current) => {
              const next = [...current];
              const last = next[next.length - 1];
              if (!last || last.role !== "assistant") return current;
              next[next.length - 1] = { ...last, model };
              return next;
            });
            refreshList().catch(() => undefined);
            refreshHealth().catch(() => undefined);
          },
          onError(message) {
            setError(message);
          },
        },
        controller.signal,
        selectedModelRef.current,
        activePlaybooksRef.current,
        images.map(({ name, mime, data }) => ({ name, mime, data })),
      );
    } catch (err) {
      if ((err as { name?: string }).name !== "AbortError") {
        setError(err instanceof Error ? err.message : "Send failed.");
      }
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    await submitText(draft, pendingImages);
  }

  async function addChatImage(file: File) {
    if (!file.type.startsWith("image/")) {
      setError("Attach a PNG, JPEG, GIF, or WebP image.");
      return;
    }
    if (file.size > MAX_CHAT_IMAGE_BYTES) {
      setError("Each image must be 8 MB or smaller.");
      return;
    }
    if (pendingImages.length >= MAX_CHAT_IMAGES) {
      setError(`Attach at most ${MAX_CHAT_IMAGES} images.`);
      return;
    }
    const pending = await fileToPending(file);
    setPendingImages((current) =>
      current.length >= MAX_CHAT_IMAGES ? current : [...current, pending],
    );
    setError(null);
  }

  async function onIngest() {
    const result = await ingestVault();
    setNotice(`Indexed ${result.files} files / ${result.chunks} chunks`);
    await refreshHealth();
    window.setTimeout(() => setNotice(null), 2500);
  }

  async function onUpload(file: File) {
    const saved = await uploadDocument(file);
    setNotice(`Saved ${saved.name || file.name}`);
    await refreshHealth();
    window.setTimeout(() => setNotice(null), 2500);
  }

  async function onSpeak(content: string) {
    await speak(content);
  }

  async function onCopy(id: string, content: string) {
    await navigator.clipboard.writeText(content);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((current) => (current === id ? null : current)), 1500);
  }

  if (bootError) {
    return (
      <div className="boot-error">
        <h1>API is not running</h1>
        <p>
          Start the backend from the repo root with <code>npm run dev</code>, then
          reload this page.
        </p>
        <p>{bootError}</p>
      </div>
    );
  }

  const lastAssistant = [...messages].reverse().find((item) => item.role === "assistant");
  const streamingId = busy ? lastAssistant?.id : null;

  return (
    <div className={sidebarOpen ? "shell" : "shell collapsed"}>
      {sidebarOpen ? (
        <button className="scrim" type="button" aria-label="Close sidebar" onClick={() => setSidebarOpen(false)} />
      ) : null}

      <aside className={sidebarOpen ? "sidebar open" : "sidebar closed"}>
        <div className="sidebar-top">
          <button className="icon-btn" type="button" aria-label="Close sidebar" onClick={() => setSidebarOpen(false)}>
            <PanelIcon />
          </button>
        </div>
        <button className="sidebar-link" type="button" onClick={() => onNewChat().catch(setCaught(setError))}>
          <EditIcon />
          New chat
        </button>
        <div className="sidebar-search">
          <div className="search-wrap">
            <SearchIcon />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search chats"
            />
          </div>
        </div>
        <div className="side-scroll">
          {filtered.length === 0 && <div className="empty-side">No chats yet</div>}
          {grouped.map((group) => (
            <section key={group.label}>
              <div className="side-label">{group.label}</div>
              {group.items.map((item) => (
                <div key={item.id} className={item.id === activeId ? "thread active" : "thread"}>
                  <button
                    type="button"
                    className="thread-main"
                    onClick={() => {
                      setActiveId(item.id);
                      closeMobileSidebar();
                    }}
                  >
                    <ChatIcon />
                    <span className="thread-title">{item.title || "New chat"}</span>
                  </button>
                  <button
                    type="button"
                    className="thread-x"
                    aria-label={`Delete ${item.title}`}
                    onClick={() => onDelete(item.id).catch(setCaught(setError))}
                  >
                    <TrashIcon />
                  </button>
                </div>
              ))}
            </section>
          ))}
        </div>
        <div className="sidebar-footer">
          <button className="sidebar-link" type="button" onClick={() => onIngest().catch(setCaught(setError))}>
            <FolderIcon />
            Index vault ({docs})
          </button>
          <button className="sidebar-link" type="button" onClick={() => fileInput.current?.click()}>
            <PlusIcon />
            Add document
          </button>
          <input
            ref={fileInput}
            className="hidden-file"
            type="file"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) onUpload(file).catch(setCaught(setError));
              event.target.value = "";
            }}
          />
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <button className="icon-btn menu-btn" type="button" aria-label="Open sidebar" onClick={() => setSidebarOpen(true)}>
            <PanelIcon />
          </button>
          <label className="model-picker">
            <span className={llmReady ? "dot ok" : "dot"} />
            <select
              aria-label="Model"
              value={selectedModel}
              disabled={busy || models.length === 0}
              onChange={(event) => setSelectedModel(event.target.value)}
            >
              {models.length === 0 && <option value="">{health?.llm.model || "No model"}</option>}
              {selectedModel && !models.includes(selectedModel) ? (
                <option value={selectedModel}>{selectedModel}</option>
              ) : null}
              {models.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <div className="top-spacer" />
          <button className="icon-btn" type="button" aria-label="New chat" onClick={() => onNewChat().catch(setCaught(setError))}>
            <EditIcon />
          </button>
        </header>

        {(error || setupMessage || notice) && (
          <div className="banner" role="status">
            <div>
              <strong>{notice ? "Vault" : error ? "Request failed" : "Local model not ready"}</strong>
              <p>{notice || error || setupMessage}</p>
            </div>
            {!notice && (
              <button type="button" className="ghost" onClick={() => refreshHealth().catch(setCaught(setError))}>
                Recheck
              </button>
            )}
          </div>
        )}

        <div className="transcript" ref={scroller}>
          <div className="transcript-inner">
            {messages.length === 0 && (
              <div className="placeholder">
                <h1>What can I help with?</h1>
                <p>Ask anything, search your vault, or have it write and run code locally.</p>
                <div className="chips">
                  {[
                    "Write a Python script that prints the first 20 Fibonacci numbers and run it.",
                    "What do you remember about me?",
                    "Search my documents for setup notes.",
                  ].map((prompt) => (
                    <button key={prompt} className="chip" type="button" onClick={() => submitText(prompt, [])}>
                      {prompt.length > 42 ? `${prompt.slice(0, 42)}…` : prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((message) => {
              if (message.role === "user") {
                return (
                  <div key={message.id} className="turn user">
                    <div className="user-bubble">
                      {message.images && message.images.length > 0 ? (
                        <div className="user-images">
                          {message.images.map((image) => (
                            <img key={image.url} src={image.url} alt={image.name} />
                          ))}
                        </div>
                      ) : null}
                      {message.content ? <div>{message.content}</div> : null}
                    </div>
                  </div>
                );
              }
              const streaming = message.id === streamingId;
              const thinking = streaming && !message.content && !(message.tools && message.tools.length);
              return (
                <div key={message.id} className="turn assistant">
                  <div className={thinking ? "avatar thinking" : "avatar"} aria-hidden="true">
                    <SparkleIcon />
                  </div>
                  <div className="assistant-body">
                    {message.tools?.map((trace, index) => (
                      <span key={`${message.id}-tool-${index}`} className="tool-chip">
                        {trace.kind === "call" ? "Using" : "Done"} {trace.name}
                        {trace.detail ? ` · ${trace.detail}` : ""}
                      </span>
                    ))}
                    {thinking ? (
                      <div className="thinking" aria-label="Thinking">
                        <span />
                        <span />
                        <span />
                      </div>
                    ) : (
                      <Markdown text={message.content} streaming={streaming} />
                    )}
                    {!streaming && message.content ? (
                      <>
                        {message.model ? <div className="msg-model">{message.model}</div> : null}
                        <div className="msg-actions">
                        <button
                          type="button"
                          aria-label="Copy"
                          onClick={() => onCopy(message.id, message.content).catch(setCaught(setError))}
                        >
                          {copiedId === message.id ? <CheckIcon /> : <CopyIcon />}
                        </button>
                        <button
                          type="button"
                          aria-label="Speak"
                          onClick={() => onSpeak(message.content).catch(setCaught(setError))}
                        >
                          <SpeakerIcon />
                        </button>
                      </div>
                      </>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="composer-wrap">
          <form className="composer-inner" onSubmit={onSubmit}>
            {playbookCatalog.length > 0 && (
              <div className="playbook-bar" aria-label="Playbooks">
                {playbookCatalog.map((item) => {
                  const on = activePlaybooks.includes(item.id);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={on ? "playbook-chip on" : "playbook-chip"}
                      title={`${item.summary}  Type /${item.id} in chat.`}
                      onClick={() =>
                        setActivePlaybooks((current) =>
                          current.includes(item.id)
                            ? current.filter((id) => id !== item.id)
                            : [...current, item.id],
                        )
                      }
                    >
                      {item.title}
                    </button>
                  );
                })}
              </div>
            )}
            <div className="composer">
              {pendingImages.length > 0 ? (
                <div className="attach-row">
                  {pendingImages.map((image) => (
                    <div key={image.id} className="attach-thumb">
                      <img src={image.dataUrl} alt={image.name} />
                      <button
                        type="button"
                        aria-label={`Remove ${image.name}`}
                        onClick={() =>
                          setPendingImages((current) => current.filter((item) => item.id !== image.id))
                        }
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}
              <div className="composer-row">
              <button
                className="icon-btn"
                type="button"
                aria-label="Attach image"
                onClick={() => imageInput.current?.click()}
              >
                <PlusIcon />
              </button>
              <input
                ref={imageInput}
                className="hidden-file"
                type="file"
                accept="image/*"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) addChatImage(file).catch(setCaught(setError));
                  event.target.value = "";
                }}
              />
              <textarea
                ref={textarea}
                value={draft}
                rows={1}
                onChange={(event) => setDraft(event.target.value)}
                onPaste={(event) => {
                  const items = event.clipboardData?.items;
                  if (!items) return;
                  for (const item of items) {
                    if (item.type.startsWith("image/")) {
                      event.preventDefault();
                      const file = item.getAsFile();
                      if (file) addChatImage(file).catch(setCaught(setError));
                    }
                  }
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
                placeholder={pendingImages.length ? "Ask about this image" : "Ask anything"}
                disabled={busy}
              />
              {busy ? (
                <button
                  className="send stop"
                  type="button"
                  aria-label="Stop"
                  onClick={() => abortRef.current?.abort()}
                >
                  <StopIcon />
                </button>
              ) : (
                <button
                  className="send"
                  type="submit"
                  disabled={!draft.trim() && pendingImages.length === 0}
                  aria-label="Send"
                >
                  <ArrowUpIcon />
                </button>
              )}
              </div>
            </div>
            <div className="hint">
              Local agent · attach an image to analyze it · Enter to send
            </div>
          </form>
        </div>
      </main>
    </div>
  );
}

function setCaught(setter: (value: string) => void) {
  return (err: unknown) => setter(err instanceof Error ? err.message : "Request failed.");
}

function PanelIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M9 4v16" />
    </svg>
  );
}

function EditIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="11" cy="11" r="7" />
      <path d="M20 20l-3.5-3.5" />
    </svg>
  );
}

function ChatIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 4V6Z" />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M4 7h16" />
      <path d="M9 7V5h6v2" />
      <path d="M7 7l1 13h8l1-13" />
    </svg>
  );
}

function FolderIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

function SparkleIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
      <path d="M12 2l1.8 6.2L20 10l-6.2 1.8L12 18l-1.8-6.2L4 10l6.2-1.8Z" />
    </svg>
  );
}

function CopyIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V5h10" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M5 12l5 5L20 7" />
    </svg>
  );
}

function SpeakerIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M4 10v4h4l5 4V6l-5 4H4Z" />
      <path d="M16 9a4 4 0 0 1 0 6" />
    </svg>
  );
}

function ArrowUpIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
      <path d="M12 19V6" />
      <path d="M6 12l6-6 6 6" />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
      <rect x="6" y="6" width="12" height="12" rx="2" />
    </svg>
  );
}
