import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "./globals.css";
import Shell from "@/components/Shell";

export const metadata: Metadata = {
  title: "AgentForge · Constrained agent teams for financial risk",
  description: "Generate, validate and evaluate AI agent teams for loan and credit risk assessment.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full">
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
