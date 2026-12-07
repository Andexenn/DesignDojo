import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AttachmentLightbox, formatFileSize } from "./AttachmentLightbox";
import type { PreviewableImage } from "@/lib/types";

// jsdom logs "Not implemented: navigation to another Document" for the download
// anchor below; the link is the browser's job, so the noise is expected here.

const diagram: PreviewableImage = {
  src: "blob:https://dojo.test/diagram-1",
  name: "order-service-architecture.png",
  media_type: "image/png",
  size_bytes: 2_621_440,
};

describe("AttachmentLightbox", () => {
  it("renders nothing when no image is selected", () => {
    render(<AttachmentLightbox image={null} onClose={vi.fn()} />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows an accessible dialog with the diagram metadata and a download link", () => {
    render(<AttachmentLightbox image={diagram} onClose={vi.fn()} />);

    const dialog = screen.getByRole("dialog", { name: diagram.name });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByText("image/png · 2.5 MB · fitted")).toBeInTheDocument();

    const download = screen.getByRole("link", { name: /download/i });
    expect(download).toHaveAttribute("href", diagram.src);
    expect(download).toHaveAttribute("download", diagram.name);
  });

  it("toggles between fit and 100% with the button and with an image click", () => {
    render(<AttachmentLightbox image={diagram} onClose={vi.fn()} />);

    const preview = screen.getByAltText(diagram.name);
    expect(preview).toHaveClass("max-h-[82vh]", "max-w-[90vw]", "object-contain");

    fireEvent.click(screen.getByRole("button", { name: /view image at 100%/i }));
    expect(screen.getByRole("button", { name: /fit image to screen/i })).toBeInTheDocument();
    expect(screen.getByAltText(diagram.name)).toHaveClass("max-w-none");
    expect(screen.getByAltText(diagram.name)).not.toHaveClass("max-h-[82vh]");

    // Clicking the 100% image zooms back out to fit.
    fireEvent.click(screen.getByAltText(diagram.name));
    expect(screen.getByRole("button", { name: /view image at 100%/i })).toBeInTheDocument();
    expect(screen.getByAltText(diagram.name)).toHaveClass("max-h-[82vh]");

    // Clicking the fitted image zooms in to native resolution.
    fireEvent.click(screen.getByAltText(diagram.name));
    expect(screen.getByAltText(diagram.name)).toHaveClass("max-w-none");
  });

  it("closes on Escape, on the close button and on a backdrop click", () => {
    const onClose = vi.fn();
    render(<AttachmentLightbox image={diagram} onClose={onClose} />);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Close image preview" }));
    expect(onClose).toHaveBeenCalledTimes(2);

    fireEvent.click(screen.getByRole("dialog", { name: diagram.name }));
    expect(onClose).toHaveBeenCalledTimes(3);
  });

  it("does not close when content inside the dialog is clicked", () => {
    const onClose = vi.fn();
    render(<AttachmentLightbox image={diagram} onClose={onClose} />);

    fireEvent.click(screen.getByAltText(diagram.name));
    fireEvent.click(screen.getByText(/^image\/png · 2\.5 MB · (fitted|100%)$/));
    // A download anchor click is a navigation jsdom cannot perform, and
    // fireEvent's native click can never be cancelled, so only the dialog
    // container's own handler is exercised here.
    fireEvent.click(screen.getByRole("link", { name: /download/i }));

    expect(onClose).not.toHaveBeenCalled();
  });

  it("omits the size when it is unknown", () => {
    render(
      <AttachmentLightbox image={{ ...diagram, size_bytes: null }} onClose={vi.fn()} />
    );

    expect(screen.getByText("image/png · fitted")).toBeInTheDocument();
  });

  it("formats byte sizes for B, KB and MB badges", () => {
    expect(formatFileSize(890)).toBe("890 B");
    expect(formatFileSize(1_536)).toBe("1.5 KB");
    expect(formatFileSize(2_621_440)).toBe("2.5 MB");
    expect(formatFileSize(null)).toBeNull();
    expect(formatFileSize(undefined)).toBeNull();
  });
});
