/**
 * Minimal WHATWG Server-Sent Events parser for `fetch()` + `ReadableStream`.
 *
 * Native `EventSource` only issues GET requests and cannot send a JSON body or
 * auth headers, so the interview stream is consumed manually here.
 */

export interface SseFrame {
  event: string;
  data: string;
}

/** Event names emitted by `turn_stream.py`; keep in sync with `SseEvent` there. */
export const SSE_EVENTS = {
  AGENT_STATUS: "agent_status",
  TOKEN: "token",
  DONE: "done",
  ERROR: "error",
} as const;

export type SseEventName = (typeof SSE_EVENTS)[keyof typeof SSE_EVENTS];

function parseFrame(raw: string): SseFrame | null {
  let event = "message";
  const dataLines: string[] = [];

  for (const line of raw.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") event = value;
    else if (field === "data") dataLines.push(value);
  }

  if (dataLines.length === 0) return null;
  return { event, data: dataLines.join("\n") };
}

export async function* readSseFrames(
  stream: ReadableStream<Uint8Array>
): AsyncGenerator<SseFrame> {
  const reader = stream.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      // Normalise CRLF/CR line endings, but keep a trailing CR until the next
      // chunk so a split "\r\n" is not mistaken for a frame boundary.
      let held = "";
      if (buffer.endsWith("\r")) {
        held = "\r";
        buffer = buffer.slice(0, -1);
      }
      buffer = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
      buffer += held;

      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const raw = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const frame = parseFrame(raw);
        if (frame) yield frame;
        boundary = buffer.indexOf("\n\n");
      }
    }

    buffer += decoder.decode();
    buffer = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    if (buffer.trim()) {
      const frame = parseFrame(buffer);
      if (frame) yield frame;
    }
  } finally {
    reader.releaseLock();
  }
}
