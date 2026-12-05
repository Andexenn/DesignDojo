import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "DesignDojo Scorecard",
  description:
    "A verified system design belt scorecard: rubric dimensions, evidence receipts and the earned belt.",
  openGraph: {
    type: "website",
    siteName: "DesignDojo",
    title: "DesignDojo Scorecard",
    description:
      "A verified system design belt scorecard: rubric dimensions, evidence receipts and the earned belt.",
    images: [
      {
        url: "/og-image.png",
        width: 1200,
        height: 630,
        alt: "DesignDojo — System Design Sparring Arena",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "DesignDojo Scorecard",
    description:
      "A verified system design belt scorecard: rubric dimensions, evidence receipts and the earned belt.",
    images: ["/og-image.png"],
  },
};

export default function ShareLayout({ children }: { children: ReactNode }) {
  return children;
}
