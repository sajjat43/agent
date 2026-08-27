export type Health = {
  ok: boolean;
  phase: number;
  llm: {
    reachable: boolean;
    base_url: string;
    backend: string;
    model: string;
    models: string[];
    chat_models?: string[];
    vision_models?: string[];
    error: string | null;
  };
  capabilities?: {
    rag: boolean;
    memory: boolean;
    tools: boolean;
    code: boolean;
    search: boolean;
    voice_tts: boolean;
    voice_stt: boolean;
    documents: number;
    vision?: boolean;
    playbooks?: { id: string; title: string; summary: string }[];
  };
};

export type Conversation = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  preview: string;
};

export type ToolTrace = {
  name: string;
  detail: string;
  kind: "call" | "result";
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
  tools?: ToolTrace[];
  model?: string;
  images?: { url: string; name: string }[];
};

export type ConversationDetail = Conversation & {
  messages: ChatMessage[];
};

async function parseError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    return JSON.stringify(body.detail || body);
  } catch {
    return `${response.status} ${response.statusText}`;
  }
}

export async function getHealth(): Promise<Health> {
  const response = await fetch("/api/health");
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function listConversations(): Promise<Conversation[]> {
  const response = await fetch("/api/conversations");
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function createConversation(): Promise<Conversation> {
  const response = await fetch("/api/conversations", { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function getConversation(id: string): Promise<ConversationDetail> {
  const response = await fetch(`/api/conversations/${id}`);
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function deleteConversation(id: string): Promise<void> {
  const response = await fetch(`/api/conversations/${id}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await parseError(response));
}

export async function ingestVault(): Promise<{ files: number; chunks: number }> {
  const response = await fetch("/api/rag/ingest", { method: "POST" });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function uploadDocument(file: File): Promise<{ path: string; chunks: number; name?: string }> {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch("/api/rag/upload", { method: "POST", body });
  if (!response.ok) throw new Error(await parseError(response));
  return response.json();
}

export async function speak(text: string): Promise<void> {
  const response = await fetch("/api/voice/speak", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) throw new Error(await parseError(response));
}

type StreamHandlers = {
  onUser: (message: ChatMessage, title: string) => void;
  onAssistantStart: (id: string) => void;
  onTool: (trace: ToolTrace) => void;
  onToken: (token: string) => void;
  onDone: (content: string, model: string) => void;
  onError: (message: string) => void;
};

export async function sendMessage(
  conversationId: string,
  content: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
  model?: string,
  playbooks?: string[],
  images?: { name: string; mime: string; data: string }[],
): Promise<void> {
  const response = await fetch(`/api/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      content,
      model: model || undefined,
      playbooks: playbooks?.length ? playbooks : undefined,
      images: images?.length ? images : undefined,
    }),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new Error(await parseError(response));
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";
    for (const chunk of chunks) {
      const line = chunk
        .split("\n")
        .filter((part) => part.startsWith("data:"))
        .map((part) => part.slice(5).trim())
        .join("");
      if (!line) continue;
      const event = JSON.parse(line) as {
        type: string;
        id?: string;
        content?: string;
        created_at?: string;
        title?: string;
        name?: string;
        detail?: string;
        model?: string;
        message?: string;
        images?: { url: string; name: string }[];
      };
      if (event.type === "user") {
        handlers.onUser(
          {
            id: event.id || "",
            role: "user",
            content: event.content || "",
            created_at: event.created_at || new Date().toISOString(),
            images: event.images,
          },
          event.title || "",
        );
      } else if (event.type === "assistant_start") {
        handlers.onAssistantStart(event.id || "");
      } else if (event.type === "tool" || event.type === "tool_result") {
        handlers.onTool({
          name: event.name || "tool",
          detail: event.detail || "",
          kind: event.type === "tool" ? "call" : "result",
        });
      } else if (event.type === "token") {
        handlers.onToken(event.content || "");
      } else if (event.type === "done") {
        handlers.onDone(event.content || "", event.model || "");
      } else if (event.type === "error") {
        handlers.onError(event.message || "Request failed.");
      }
    }
  }
}
