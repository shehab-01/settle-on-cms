"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { InviteOutcome } from "@/types/user";

/** "Email sent" — or, when sending failed, the link to hand over manually. */
export function InviteResult({ email, outcome }: { email: string; outcome: InviteOutcome }) {
  const [copied, setCopied] = React.useState(false);

  if (outcome.emailSent) {
    return (
      <p className="text-sm leading-relaxed text-slate-600">
        <b className="text-slate-800">{email}</b> 으로 초대 메일을 보냈습니다. 받은 링크에서
        비밀번호를 설정하면 바로 로그인할 수 있습니다. (링크 유효기간 7일)
      </p>
    );
  }

  async function copy() {
    if (!outcome.inviteUrl) return;
    try {
      await navigator.clipboard.writeText(outcome.inviteUrl);
      setCopied(true);
    } catch {
      /* clipboard blocked (http) — the field is selectable */
    }
  }

  return (
    <div className="grid gap-2.5">
      <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium leading-relaxed text-amber-800">
        계정은 만들어졌지만 초대 메일을 보내지 못했습니다(메일 서버 설정 확인 필요). 아래 링크를{" "}
        <b>{email}</b> 님에게 직접 전달하세요. 링크는 한 번만 사용할 수 있습니다.
      </p>
      {outcome.inviteUrl && (
        <div className="flex gap-2">
          <input
            readOnly
            value={outcome.inviteUrl}
            onFocus={(e) => e.currentTarget.select()}
            className="h-8 min-w-0 flex-1 rounded-md border border-slate-200 bg-slate-50 px-2 text-xs text-slate-600"
          />
          <Button size="sm" variant="outline" onClick={copy}>
            {copied ? "복사됨" : "복사"}
          </Button>
        </div>
      )}
    </div>
  );
}

/** Standalone dialog for showing the result of a re-sent invite. */
export function InviteResultDialog({
  result,
  onClose,
}: {
  result: { email: string; outcome: InviteOutcome } | null;
  onClose: () => void;
}) {
  return (
    <Dialog open={result !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>초대 재발송</DialogTitle>
        </DialogHeader>
        {result && <InviteResult email={result.email} outcome={result.outcome} />}
        <DialogFooter>
          <Button onClick={onClose}>확인</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
