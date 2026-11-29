import type { Metadata } from "next";
import "./globals.css";

const GOOGLE_FONTS_HREF =
  "https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&family=Noto+Sans+JP:wght@400;500;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap";

export const metadata: Metadata = {
  title: "DesignDojo — System Design Sparring Arena",
  description:
    "Multi-agent system design interview arena with disciplined stage gates, chaos stress-testing, and evidence-backed belt rankings.",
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
