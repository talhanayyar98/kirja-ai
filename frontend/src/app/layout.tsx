/**
 * Root layout: the HTML shell shared by every page: background, header with the logo, and
 * the disclaimer footer.
 */
import type { Metadata } from "next";
import Link from "next/link";

import { Disclaimer } from "@/components/common/Disclaimer";
import { Logo } from "@/components/common/Logo";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "Kirje",
  description: "Understand official Finnish letters: what they say, what to do, and by when.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col font-sans">
        <div aria-hidden="true" className="app-backdrop">
          <div className="app-backdrop-glow app-backdrop-glow-a" />
          <div className="app-backdrop-glow app-backdrop-glow-b" />
        </div>
        <header className="mx-auto flex w-full max-w-6xl items-center px-6 pt-6">
          <Link
            href="/"
            className="rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand-600"
          >
            <Logo />
          </Link>
        </header>
        {children}
        <Disclaimer />
      </body>
    </html>
  );
}
