"use client";

import React, { useEffect, useState } from "react";
import { Download, Maximize2, Minimize2, X } from "lucide-react";

import type { PreviewableImage } from "@/lib/types";

interface AttachmentLightboxProps {
  image: PreviewableImage | null;
  onClose: () => void;
}

type ZoomMode = "fit" | "actual";

/** Human-readable byte size that mirrors how file managers report it. */
export function formatFileSize(sizeBytes: number | null | undefined): string | null {
  if (typeof sizeBytes !== "number" || !Number.isFinite(sizeBytes) || sizeBytes < 0) {
    return null;
  }
  if (sizeBytes < 1024) return `${sizeBytes} B`;
  if (sizeBytes < 1024 * 1024) {
    const kb = sizeBytes / 1024;
    return `${kb >= 100 ? Math.round(kb) : kb.toFixed(1)} KB`;
  }
  const mb = sizeBytes / (1024 * 1024);
  return `${mb >= 10 ? Math.round(mb) : mb.toFixed(1)} MB`;
}

/** Full-resolution diagram viewer: fit-to-screen first, 100% for readable arrows and labels. */
export function AttachmentLightbox({ image, onClose }: AttachmentLightboxProps) {
  const [zoom, setZoom] = useState<ZoomMode>("fit");

  // Every newly opened diagram starts fitted to the viewport.
  useEffect(() => {
    setZoom("fit");
  }, [image?.src]);

  useEffect(() => {
    if (!image) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [image, onClose]);

  if (!image) return null;

  const sizeLabel = formatFileSize(image.size_bytes);
  const isActual = zoom === "actual";
  const toggleZoom = () => setZoom((prev) => (prev === "fit" ? "actual" : "fit"));

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={image.name}
      className="fixed inset-0 z-[95] flex flex-col bg-black/85 backdrop-blur-sm animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="relative flex flex-1 flex-col min-h-0"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="flex items-center gap-3 px-4 py-3 border-b border-white/[0.08] shrink-0">
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-slate-100" title={image.name}>
              {image.name}
            </p>
            <p className="truncate text-[11px] font-mono text-slate-500">
              {image.media_type}
              {sizeLabel ? ` · ${sizeLabel}` : ""}
              {isActual ? " · 100%" : " · fitted"}
            </p>
          </div>

          <button
            type="button"
            onClick={toggleZoom}
            aria-label={isActual ? "Fit image to screen" : "View image at 100%"}
            title={isActual ? "Fit to screen" : "View at 100%"}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-white/[0.1] bg-white/[0.05] px-2.5 text-[11px] font-medium text-slate-200 transition-colors hover:bg-white/[0.1]"
          >
            {isActual ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            <span>{isActual ? "Fit" : "100%"}</span>
          </button>

          <a
            href={image.src}
            download={image.name}
            aria-label={`Download ${image.name}`}
            title="Download image"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-white/[0.1] bg-white/[0.05] px-2.5 text-[11px] font-medium text-slate-200 transition-colors hover:bg-white/[0.1]"
            onClick={(event) => event.stopPropagation()}
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download</span>
          </a>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close image preview"
            title="Close"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-white/[0.1] hover:text-slate-100"
          >
            <X className="w-4 h-4" />
          </button>
        </header>

        {isActual ? (
          <div className="flex-1 min-h-0 overflow-auto p-4 sm:p-6">
            <div className="flex min-h-full min-w-full items-start justify-center">
              {/* Native resolution: scroll instead of downscaling so diagram text stays crisp. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={image.src}
                alt={image.name}
                onClick={toggleZoom}
                title="Click to fit to screen"
                className="block max-w-none cursor-zoom-out"
              />
            </div>
          </div>
        ) : (
          <div className="flex flex-1 min-h-0 items-center justify-center p-4 sm:p-6">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={image.src}
              alt={image.name}
              onClick={toggleZoom}
              title="Click to view at 100%"
              className="max-h-[82vh] max-w-[90vw] cursor-zoom-in object-contain rounded-lg shadow-2xl"
            />
          </div>
        )}
      </div>
    </div>
  );
}
