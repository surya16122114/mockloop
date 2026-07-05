import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MockLoop",
  description: "Voice-first AI mock interviewer",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
