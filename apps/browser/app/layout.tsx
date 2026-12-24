import type { Metadata } from "next";
import "@fontsource/im-fell-double-pica/400.css";
import "@fontsource/im-fell-double-pica/400-italic.css";
import "@fontsource/martian-mono/400.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "ELSEWHERE",
  description: "The internet beyond ours.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
