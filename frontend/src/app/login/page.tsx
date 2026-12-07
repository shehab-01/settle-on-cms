"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { AuthCard, FormError, FormNotice } from "@/components/auth/auth-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { homeFor, login, safeNext } from "@/lib/api/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [next, setNext] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  React.useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setNext(safeNext(params.get("next")));
    if (params.get("reason") === "logged_out") setNotice("로그아웃되었습니다.");
  }, []);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError("이메일과 비밀번호를 입력하세요.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await login(email.trim(), password);
      // Operators never land on tenant pages, so ignore ?next= for them.
      const dest = me.role === "super_admin" ? "/admin" : (next ?? homeFor(me));
      router.replace(dest);
    } catch (err) {
      setError(err instanceof Error ? err.message : "로그인에 실패했습니다.");
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="로그인"
      subtitle="초대받은 이메일과 비밀번호로 로그인하세요."
      footer="계정이 없으신가요? 소속 대학 관리자에게 초대를 요청하세요."
    >
      {notice && <FormNotice>{notice}</FormNotice>}
      <FormError message={error} />

      <form onSubmit={onSubmit} className="grid gap-3.5" noValidate>
        <div className="grid gap-1.5">
          <Label htmlFor="email" className="text-xs font-semibold text-slate-500">
            이메일
          </Label>
          <Input
            id="email"
            type="email"
            autoComplete="username"
            autoFocus
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="user@univ.ac.kr"
          />
        </div>
        <div className="grid gap-1.5">
          <div className="flex items-center justify-between">
            <Label htmlFor="password" className="text-xs font-semibold text-slate-500">
              비밀번호
            </Label>
            <Link
              href="/forgot-password"
              className="text-[11px] font-semibold text-blue hover:underline"
            >
              비밀번호 찾기
            </Link>
          </div>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" disabled={busy} className="mt-1 w-full">
          {busy ? "로그인 중…" : "로그인"}
        </Button>
      </form>
    </AuthCard>
  );
}
