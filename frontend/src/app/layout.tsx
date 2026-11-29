import type { Metadata } from "next";
import { JetBrains_Mono, Noto_Sans_JP, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const plusJakartaSans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-sans",
  display: "swap",
});

const notoSansJP = Noto_Sans_JP({
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  variable: "--font-kanji",
  display: "swap",
});

const jetBrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono",
  display: "swap",
});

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
    <html
      lang="en"
      className={`${plusJakartaSans.variable} ${notoSansJP.variable} ${jetBrainsMono.variable}`}
    >
      <body className="font-sans antialiased bg-obsidian text-slate-100 min-h-screen selection:bg-torii/30 selection:text-white">
        {children}
      </body>
    </html>
  );
}
