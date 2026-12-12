"use client";

import { SaudeShell } from "@/components/lwk-saude/SaudeShell";

export default function LwkSaudeLayout({ children }: { children: React.ReactNode }) {
  return <SaudeShell>{children}</SaudeShell>;
}
