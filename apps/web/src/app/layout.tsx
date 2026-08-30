import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Click to Clip — Turn long videos into clips worth watching",
    template: "%s · Click to Clip",
  },
  description:
    "Paste your video, let AI find the best moments, and turn them into ready-to-post clips with captions, vertical layouts and downloads.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
