import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const buildSessionAuthHeaders = vi.fn().mockResolvedValue({});

vi.mock("@/lib/session-auth", () => ({
  buildSessionAuthHeaders: () => buildSessionAuthHeaders(),
}));

import { ChatAttachmentPreview } from "./ChatAttachmentPreview";
import type { AttachmentRef } from "@/lib/types";

const attachment: AttachmentRef = {
  name: "ledger-service.png",
  media_type: "image/png",
  attachment_id: "att_0123456789abcdef0123456789abcdef",
  object_key: "sessions/ses-1/att_0123456789abcdef0123456789abcdef.png",
  size_bytes: 1536,
};

const OBJECT_URL = "blob:https://dojo.test/ledger";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    blob: async () => new Blob(["bytes"], { type: "image/png" }),
  } as unknown as Response;
}

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  buildSessionAuthHeaders.mockResolvedValue({ Authorization: "Bearer guest-token" });
  fetchMock = vi.fn().mockResolvedValue(jsonResponse({}));
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(URL, "createObjectURL").mockReturnValue(OBJECT_URL);
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("ChatAttachmentPreview", () => {
  it("fetches the authenticated attachment and opens the full preview on click", async () => {
    const onPreview = vi.fn();
    render(
      <ChatAttachmentPreview
        sessionId="ses-1"
        attachment={attachment}
        onPreview={onPreview}
        authKey="guest"
      />
    );

    const thumb = await screen.findByRole("button", {
      name: /inspect full diagram ledger-service\.png/i,
    });

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining(
        `/interview/ses-1/attachments/${attachment.attachment_id}`
      ),
      expect.objectContaining({
        headers: { Authorization: "Bearer guest-token" },
      })
    );
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
    expect(screen.getByAltText("ledger-service.png")).toHaveAttribute("src", OBJECT_URL);
    expect(screen.getByText("1.5 KB")).toBeInTheDocument();

    fireEvent.click(thumb);

    expect(onPreview).toHaveBeenCalledWith({
      src: OBJECT_URL,
      name: "ledger-service.png",
      media_type: "image/png",
      size_bytes: 1536,
    });
  });

  it("revokes the object URL when the bubble unmounts", async () => {
    const { unmount } = render(
      <ChatAttachmentPreview
        sessionId="ses-1"
        attachment={attachment}
        onPreview={vi.fn()}
      />
    );

    await screen.findByRole("button", {
      name: /inspect full diagram ledger-service\.png/i,
    });

    unmount();

    expect(URL.revokeObjectURL).toHaveBeenCalledWith(OBJECT_URL);
  });

  it("falls back to a filename chip without a stored attachment id", () => {
    render(
      <ChatAttachmentPreview
        sessionId="ses-1"
        attachment={{ name: "sketch.png", media_type: "image/png" }}
        onPreview={vi.fn()}
      />
    );

    expect(screen.getByText("sketch.png")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /inspect full diagram/i })
    ).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("falls back to a filename chip when the download fails", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Attachment not found." }, 404));

    render(
      <ChatAttachmentPreview
        sessionId="ses-1"
        attachment={attachment}
        onPreview={vi.fn()}
      />
    );

    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: /inspect full diagram/i })
      ).not.toBeInTheDocument()
    );
    expect(screen.getByText("ledger-service.png")).toBeInTheDocument();
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });
});
