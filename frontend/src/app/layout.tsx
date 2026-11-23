/**
 * Root layout: the HTML shell shared by every page, including the disclaimer footer.
 */
import type { Metadata } from "next";

import { Disclaimer } from "@/components/common/Disclaimer";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "Kirje",
  description: "Understand official Finnish letters: what they say, what to do, and by when.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col font-sans">
        {children}
        <Disclaimer />
      </body>
    </html>
  );
}
