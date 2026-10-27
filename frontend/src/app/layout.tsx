import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DesignDojo 🥋 | AI System Design Interview Panel",
  description: "FAANG-style multi-agent system design interview panel with live stress-testing and evidence-backed belt rankings.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased bg-[#090d16] text-slate-100 min-h-screen">
        {children}
      </body>
    </html>
  );
}
