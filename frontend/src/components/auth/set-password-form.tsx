"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { AuthCard, FormError } from "@/components/auth/auth-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  getLinkInfo,
  homeFor,
  setPasswordWithToken,
  type LinkInfo,
} from "@/lib/api/auth";

const MIN_LENGTH = 8;

/**
 * Lands from an emailed link (/invite?token=… or /reset-password?token=…).
 * Both set a password and sign the user in; an invite can also set the name.
 */
export function SetPasswordForm({ mode }: { mode: "invite" | "reset" }) {
  const router = useRouter();
  const [token, setToken] = React.useState<string | null>(null);
  const [info, setInfo] = React.useState<LinkInfo | null>(null);
  const [linkError, setLinkError] = React.useState<string | null>(null);
  const [name, setName] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirm, setConfirm] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("token");
    if (!t) {
      setLinkError("링크에 토큰이 없습니다. 이메일의 링크를 다시 열어 주세요.");
      return;
    }
    setToken(t);
    getLinkInfo(t)
      .then((i) => {
        setInfo(i);
        setName(i.name ?? "");
      })
      .catch((e) => setLinkError(e instanceof Error ? e.message : "유효하지 않은 링크입니다."));
  }, []);

  const isInvite = (info?.purpose ?? mode) === "invite";

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    if (password.length < MIN_LENGTH) {
      setError(`비밀번호는 ${MIN_LENGTH}자 이상이어야 합니다.`);
      return;
    }
    if (password !== confirm) {
      setError("비밀번호가 일치하지 않습니다.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await setPasswordWithToken({
        token,
        password,
        name: isInvite ? name.trim() || undefined : undefined,
      });
      router.replace(homeFor(me));
    } catch (err) {
      setError(err instanceof Error ? err.message : "비밀번호 설정에 실패했습니다.");
      setBusy(false);
    }
  }

  const backToLogin = (
    <Link href="/login" className="font-semibold text-blue hover:underline">
      로그인으로 돌아가기
    </Link>
  );

  if (linkError) {
    return (
      <AuthCard title={mode === "invite" ? "초대 링크" : "비밀번호 재설정"} footer={backToLogin}>
        <FormError message={linkError} />
        {mode === "reset" && (
          <Link
            href="/forgot-password"
            className="block text-center text-xs font-semibold text-blue hover:underline"
          >
            재설정 링크 다시 받기
          </Link>
        )}
      </AuthCard>
    );
  }

  if (!info) {
    return (
      <AuthCard title={mode === "invite" ? "초대 수락" : "비밀번호 재설정"}>
        <p className="text-xs text-slate-400">링크 확인 중…</p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title={isInvite ? "초대 수락" : "새 비밀번호 설정"}
      subtitle={
        isInvite ? (
          <>
            {info.tenant_name ? <b className="text-slate-700">{info.tenant_name}</b> : "인증관리 시스템"}
            에 초대되었습니다. 사용할 비밀번호를 설정하세요.
          </>
        ) : (
          "새 비밀번호를 설정하면 바로 로그인됩니다. 다른 기기의 로그인은 해제됩니다."
        )
      }
      footer={backToLogin}
    >
      <FormError message={error} />
      <form onSubmit={onSubmit} className="grid gap-3.5" noValidate>
        <div className="grid gap-1.5">
          <Label htmlFor="email" className="text-xs font-semibold text-slate-500">
            이메일
          </Label>
          {/* username field so password managers save the right account */}
          <Input id="email" type="email" autoComplete="username" value={info.email} readOnly disabled />
        </div>
        {isInvite && (
          <div className="grid gap-1.5">
            <Label htmlFor="name" className="text-xs font-semibold text-slate-500">
              이름
            </Label>
            <Input
              id="name"
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="예: 김담당"
              maxLength={100}
            />
          </div>
        )}
        <div className="grid gap-1.5">
          <Label htmlFor="password" className="text-xs font-semibold text-slate-500">
            비밀번호 <span className="font-normal text-slate-400">({MIN_LENGTH}자 이상)</span>
          </Label>
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="confirm" className="text-xs font-semibold text-slate-500">
            비밀번호 확인
          </Label>
          <Input
            id="confirm"
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </div>
        <Button type="submit" disabled={busy} className="mt-1 w-full">
          {busy ? "설정 중…" : isInvite ? "비밀번호 설정하고 시작하기" : "비밀번호 변경"}
        </Button>
      </form>
    </AuthCard>
  );
}
