import type { Metadata } from "next";
import "katex/dist/katex.min.css";
import "./globals.css";

const GOOGLE_FONTS_HREF =
  "https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap";

const SITE_TITLE = "DesignDojo — System Design Sparring Arena";
const SITE_DESCRIPTION =
  "The AI System Design Interview Panel that Fights Back. Practice with 5 opinionated specialists, live architecture whiteboards, and evidence-backed belt rankings.";

const siteUrl = (process.env.NEXT_PUBLIC_SITE_URL || "").trim();

export const metadata: Metadata = {
  ...(siteUrl ? { metadataBase: new URL(siteUrl) } : {}),
  title: SITE_TITLE,
  description: SITE_DESCRIPTION,
  applicationName: "DesignDojo",
  openGraph: {
    type: "website",
    siteName: "DesignDojo",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: [
      {
        url: "/og-image.png",
        width: 1200,
        height: 630,
        alt: SITE_TITLE,
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: ["/og-image.png"],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link rel="stylesheet" href={GOOGLE_FONTS_HREF} />
      </head>
      <body className="font-sans antialiased bg-obsidian text-slate-100 min-h-screen selection:bg-torii/30 selection:text-white">
        {children}
      </body>
    </html>
  );
}
