import type { Metadata } from "next";
import React from "react";
import { AppProviders } from "@/lib/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "ARCHON AI — Architectural Design & Construction Intelligence",
  description:
    "AI-native, geometry-aware architectural design, multi-floor modeling, and construction intelligence platform.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}): React.ReactElement {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
