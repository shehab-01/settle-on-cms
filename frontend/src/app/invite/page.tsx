import type { Metadata } from "next";

import { SetPasswordForm } from "@/components/auth/set-password-form";

// The URL carries a one-time token: never leak it in a Referer header.
export const metadata: Metadata = {
  title: "초대 수락 — SettleOn",
  referrer: "no-referrer",
};

export default function InvitePage() {
  return <SetPasswordForm mode="invite" />;
}
