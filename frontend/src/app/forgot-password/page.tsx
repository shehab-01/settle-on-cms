"use client";

import * as React from "react";
import Link from "next/link";

import { AuthCard, FormError, FormNotice } from "@/components/auth/auth-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { requestPasswordReset } from "@/lib/api/auth";

export default function ForgotPasswordPage() {
  const [email, setEmail] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [sent, setSent] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim() || !email.includes("@")) {
      setError("유효한 이메일을 입력하세요.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await requestPasswordReset(email.trim());
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "요청에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="비밀번호 찾기"
      subtitle="가입된 이메일을 입력하면 비밀번호 재설정 링크를 보내드립니다."
      footer={
        <Link href="/login" className="font-semibold text-blue hover:underline">
          로그인으로 돌아가기
        </Link>
      }
    >
      {sent ? (
        <FormNotice>
          입력하신 이메일로 등록된 계정이 있다면 재설정 링크를 보냈습니다. 메일함(스팸함 포함)을
          확인해 주세요. 링크는 1시간 동안 유효합니다.
        </FormNotice>
      ) : (
        <>
          <FormError message={error} />
          <form onSubmit={onSubmit} className="grid gap-3.5" noValidate>
            <div className="grid gap-1.5">
              <Label htmlFor="email" className="text-xs font-semibold text-slate-500">
                이메일
              </Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                autoFocus
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="user@univ.ac.kr"
              />
            </div>
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? "전송 중…" : "재설정 링크 받기"}
            </Button>
          </form>
        </>
      )}
    </AuthCard>
  );
}
