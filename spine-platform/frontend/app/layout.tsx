import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { AuthProvider } from "@/components/AuthProvider";
import { AppProviders } from "@/providers/app-providers";
import "./theme.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Academian Spine Platform",
  description:
    "Generate, review, and export CTE Spines and CRE/USMO workbooks.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body suppressHydrationWarning>
        <AuthProvider>
          <AppProviders>{children}</AppProviders>
        </AuthProvider>
      </body>
    </html>
  );
}
