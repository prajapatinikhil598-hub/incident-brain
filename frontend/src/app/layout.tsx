import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "IncidentBrain — Autonomous SRE War Room",
  description: "Self-learning SRE incident triage powered by Hindsight 4-Network Memory & Groq",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
