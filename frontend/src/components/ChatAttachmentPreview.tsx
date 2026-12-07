"use client";

import React, { useEffect, useState } from "react";
import { ImagePlus, ZoomIn } from "lucide-react";

import { formatFileSize } from "@/components/AttachmentLightbox";
import { apiUrl } from "@/lib/dojo-constants";
import { buildSessionAuthHeaders } from "@/lib/session-auth";
import type { AttachmentRef, PreviewableImage } from "@/lib/types";

interface ChatAttachmentPreviewProps {
  sessionId: string | null;
  attachment: AttachmentRef;
  onPreview: (image: PreviewableImage) => void;
  /** Auth identity the object URL was minted for; a different account re-fetches. */
  authKey?: string;
}

/** Compact chip used when the original bytes are not (or no longer) reachable. */
function FilenameChip({ attachment }: { attachment: AttachmentRef }) {
  const sizeLabel = formatFileSize(attachment.size_bytes);
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-md border border-white/[0.1] bg-white/[0.05] px-2 py-1 text-[10px] text-slate-300">
      <ImagePlus className="w-3 h-3 text-katana shrink-0" />
      <span className="max-w-[180px] truncate">{attachment.name}</span>
      {sizeLabel ? (
        <span className="font-mono text-slate-500 shrink-0">{sizeLabel}</span>
      ) : null}
    </span>
  );
}

/**
 * One diagram posted in a candidate turn.
 *
 * Stored attachments are streamed back through the authenticated download route and
 * shown as a clickable thumbnail; anything that cannot be fetched degrades to a chip.
 */
export function ChatAttachmentPreview({
  sessionId,
  attachment,
  onPreview,
  authKey: _authKey,
}: ChatAttachmentPreviewProps) {
  const attachmentId = attachment.attachment_id ?? null;
  const canFetch = Boolean(attachmentId && sessionId);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState<boolean>(canFetch);

  useEffect(() => {
    setObjectUrl(null);
    setFailed(false);
    if (!attachmentId || !sessionId) {
      setLoading(false);
      return;
    }

    setLoading(true);
    const controller = new AbortController();
    let cancelled = false;
    let createdUrl: string | null = null;

    void (async () => {
      try {
        const headers = await buildSessionAuthHeaders();
        if (cancelled) return;
        const res = await fetch(
          apiUrl(`/interview/${sessionId}/attachments/${attachmentId}`),
          { headers, signal: controller.signal }
        );
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        if (cancelled) return;
        createdUrl = URL.createObjectURL(blob);
        setObjectUrl(createdUrl);
      } catch {
        if (!cancelled) setFailed(true);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      controller.abort();
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [attachmentId, sessionId]);

  const sizeLabel = formatFileSize(attachment.size_bytes);

  if (!canFetch || failed) {
    return <FilenameChip attachment={attachment} />;
  }

  if (loading || !objectUrl) {
    return (
      <span
        aria-hidden="true"
        className="inline-flex items-center gap-2 rounded-lg border border-white/[0.1] bg-white/[0.04] p-1.5"
      >
        <span className="block h-12 w-12 animate-pulse rounded-md bg-white/[0.08]" />
        <span className="block h-2.5 w-20 animate-pulse rounded-full bg-white/[0.08]" />
      </span>
    );
  }

  return (
    <button
      type="button"
      onClick={() =>
        onPreview({
          src: objectUrl,
          name: attachment.name,
          media_type: attachment.media_type,
          size_bytes: attachment.size_bytes ?? undefined,
        })
      }
      aria-label={`Inspect full diagram ${attachment.name}`}
      title="Inspect the full-resolution diagram"
      className="group/preview inline-flex max-w-full items-center gap-2 rounded-lg border border-white/[0.1] bg-white/[0.04] p-1.5 text-left transition-colors hover:border-white/[0.22] hover:bg-white/[0.08]"
    >
      <span className="relative shrink-0 overflow-hidden rounded-md border border-white/[0.1]">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={objectUrl}
          alt={attachment.name}
          className="h-12 w-12 object-cover"
        />
        <span className="absolute inset-0 flex items-center justify-center bg-black/45 opacity-0 transition-opacity duration-150 group-hover/preview:opacity-100">
          <ZoomIn className="h-4 w-4 text-white" />
        </span>
      </span>
      <span className="flex min-w-0 flex-col">
        <span className="max-w-[180px] truncate text-[11px] font-medium text-slate-200">
          {attachment.name}
        </span>
        <span className="inline-flex items-center gap-1 text-[10px] text-slate-500">
          {sizeLabel ? (
            <span className="rounded bg-white/[0.06] px-1 py-0.5 font-mono">{sizeLabel}</span>
          ) : null}
          <span>tap to inspect</span>
        </span>
      </span>
    </button>
  );
}
