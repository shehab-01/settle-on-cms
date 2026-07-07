"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { resetTenantData } from "@/lib/api/tenant";
import { useAuthStore } from "@/stores/auth-store";

const CONFIRM_WORD = "초기화";

/** 위험 구역 — wipe this tenant's uploaded + computed data. Admins only. */
export function DangerZone() {
  const canManage = useAuthStore((s) => s.canManageUsers);
  const [open, setOpen] = React.useState(false);
  const [confirmText, setConfirmText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState<string | null>(null);

  if (!canManage) return null; // office members don't see the reset

  async function doReset() {
    setBusy(true);
    setResult(null);
    try {
      const res = await resetTenantData();
      const d = res.deleted ?? {};
      setResult(
        `초기화 완료 · 학생 ${d.students ?? 0} · 지표결과 ${d.indicator_results ?? 0} · 업로드 ${d.upload_batches ?? 0}건 삭제. 새로고침합니다…`,
      );
      setConfirmText("");
      setTimeout(() => window.location.reload(), 1400);
    } catch (e) {
      setResult(e instanceof Error ? e.message : "초기화에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard title="위험 구역" className="mt-4">
      <p className="mb-3 text-xs leading-relaxed text-slate-500">
        업로드된 <b>학생 데이터와 지표 계산 결과</b>가 모두 삭제됩니다. 대학 기준 설정,
        사용자, 증빙자료, 규칙은 유지됩니다.{" "}
        <b className="text-red">이 작업은 되돌릴 수 없습니다.</b>
      </p>

      <Dialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (!o) {
            setConfirmText("");
            setResult(null);
          }
        }}
      >
        <DialogTrigger asChild>
          <Button variant="destructive" size="sm">
            데이터 초기화
          </Button>
        </DialogTrigger>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>데이터 초기화</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs leading-relaxed text-slate-600">
            <p>
              업로드된 학생·비자·성적·등록금·법령·상담 등{" "}
              <b>모든 업로드 데이터와 지표 계산 결과</b>가 삭제됩니다. 되돌릴 수 없습니다.
            </p>
            <p>
              계속하려면 아래에 <b className="text-red">{CONFIRM_WORD}</b> 를 입력하세요.
            </p>
            <Input
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder={CONFIRM_WORD}
            />
            {result && <p className="font-semibold text-slate-700">{result}</p>}
          </div>
          <DialogFooter>
            <Button
              variant="destructive"
              disabled={confirmText.trim() !== CONFIRM_WORD || busy}
              onClick={doReset}
            >
              {busy ? "초기화 중…" : "초기화 실행"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </SectionCard>
  );
}
