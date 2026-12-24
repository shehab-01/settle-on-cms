"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { downloadTenantBackup, getResetPreview, resetTenantData, type TenantBackup } from "@/lib/api/tenant";
import { useAuthStore } from "@/stores/auth-store";
import { useClosedYear, useOtherYear, useYear } from "@/stores/year-store";

const CONFIRM_WORD = "초기화";

/** What a reset deletes, grouped for the confirmation text (table → group). */
const GROUPS: [string, string[]][] = [
  ["학생 명단과 학생별 자료", ["students", "tuition_records", "law_education_completions", "language_scores", "topik_scores",
    "attendance_records", "dropout_records", "illegal_stay_confirmations", "visa_records", "visa_change_requests",
    "counseling_records"]],
  ["법령교육 운영 · 내국인 집계", ["law_education_sessions", "domestic_tuition_inputs"]],
  ["소명 · 소명 증빙", ["exemption_records", "claim_evidence_files"]],
  ["공시값 · 공시 증빙", ["disclosure_values", "disclosure_imports", "disclosure_evidence_files"]],
  ["대학 검토 값 · 보완 입력 · 업로드 이력", ["ieqas_review_values", "supplement_inputs", "upload_undos", "upload_batches"]],
  ["지표 결과", ["indicator_results", "verdict_results"]],
];

const fmtSize = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`);
const fmtTime = (s: string | null) => (s ? new Date(s).toLocaleString("ko-KR", { dateStyle: "short", timeStyle: "short" }) : "");

/**
 * 위험 구역 (WO §7): 데이터 초기화 after 재인증 (password) and the word 초기화. The server takes an automatic
 * backup first and writes an audit log; audit logs are never deleted. School admins only.
 */
export function DangerZone() {
  const year = useYear();
  const past = useOtherYear();
  const closed = useClosedYear() !== null;
  const canManage = useAuthStore((s) => s.canManageUsers);
  const [open, setOpen] = React.useState(false);
  const [counts, setCounts] = React.useState<Record<string, number> | null>(null);
  const [backups, setBackups] = React.useState<TenantBackup[]>([]);
  const [password, setPassword] = React.useState("");
  const [confirmText, setConfirmText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [done, setDone] = React.useState<string | null>(null);

  const load = React.useCallback(() => {
    getResetPreview()
      .then((p) => {
        setCounts(p.counts);
        setBackups(p.backups);
      })
      .catch(() => undefined);
  }, []);
  React.useEffect(() => {
    if (canManage) load();
  }, [canManage, load]);

  if (!canManage) return null; // office members don't see the reset

  async function doReset() {
    setBusy(true);
    setError(null);
    try {
      const res = await resetTenantData(password, confirmText);
      const total = Object.values(res.deleted).reduce((a, b) => a + b, 0);
      setDone(`초기화했습니다 · ${total.toLocaleString("ko-KR")}건 삭제 · 백업 ${fmtSize(res.backup.size_bytes)} 저장. 새로고침합니다…`);
      setPassword("");
      setConfirmText("");
      setTimeout(() => window.location.reload(), 1600);
    } catch (e) {
      setError(e instanceof Error ? e.message : "초기화하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  const total = counts ? Object.values(counts).reduce((a, b) => a + b, 0) : null;

  return (
    <SectionCard title="위험 구역" className="mt-4">
      <p className="mb-3 text-xs leading-relaxed text-slate-500">
        업로드한 <b>학생 자료, 소명·증빙, 공시값과 {year}년 지표 결과</b>를 모두 삭제합니다. 대학 기준 설정, 사용자, 규칙,
        학과→계열, 운영센터 기록, {past ? "비자·상담 기록, " : ""}다른 연도의 자료와 인증이력, 마감 보관본, 감사 로그는 남습니다. 삭제 전에 자동으로 백업하고 감사 로그에
        기록합니다. <b className="text-red">화면에서는 되돌릴 수 없습니다.</b>
      </p>

      <Dialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (!o) {
            setPassword("");
            setConfirmText("");
            setError(null);
          } else load();
        }}
      >
        <DialogTrigger asChild>
          <Button variant="destructive" size="sm" disabled={closed}>
            데이터 초기화
          </Button>
        </DialogTrigger>
        {closed && <span className="ml-2 text-[11.5px] font-semibold text-slate-400">마감된 연도는 초기화할 수 없습니다.</span>}
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>평가연도 {year} 데이터 초기화</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs leading-relaxed text-slate-600">
            {counts && (
              <div className="rounded-md bg-slate-50 px-3 py-2">
                <div className="mb-1 font-bold text-slate-700">삭제 대상 {total?.toLocaleString("ko-KR")}건</div>
                {GROUPS.map(([label, tables]) => {
                  const n = tables.reduce((a, t) => a + (counts[t] ?? 0), 0);
                  return n ? (
                    <div key={label} className="flex justify-between">
                      <span>{label}</span>
                      <span className="tabular-nums">{n.toLocaleString("ko-KR")}</span>
                    </div>
                  ) : null;
                })}
              </div>
            )}
            <p>삭제 전에 지우는 자료 전체를 백업합니다. 백업은 이 화면에서 내려받을 수 있습니다.</p>
            <label className="block">
              <span className="mb-1 block font-semibold text-slate-700">비밀번호 (재인증)</span>
              <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            <label className="block">
              <span className="mb-1 block font-semibold text-slate-700">
                확인 문구: <b className="text-red">{CONFIRM_WORD}</b> 를 입력하세요
              </span>
              <Input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} placeholder={CONFIRM_WORD} />
            </label>
            {error && <p className="font-semibold text-red">{error}</p>}
            {done && <p className="font-semibold text-green">{done}</p>}
          </div>
          <DialogFooter>
            <Button variant="destructive" disabled={!password || confirmText.trim() !== CONFIRM_WORD || busy || !!done} onClick={doReset}>
              {busy ? "백업 후 초기화 중…" : "백업 후 초기화"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {backups.length > 0 && (
        <div className="mt-4">
          <div className="mb-1.5 text-[11.5px] font-bold text-slate-600">삭제 전 백업</div>
          <div className="divide-y divide-slate-100 rounded-md border border-slate-100 text-[11.5px]">
            {backups.map((b) => (
              <div key={b.id} className="flex items-center justify-between px-3 py-1.5">
                <span className="text-slate-600">
                  {fmtTime(b.created_at)} · {b.reason === "draft" ? "초안 삭제" : "초기화"} · {b.rows.toLocaleString("ko-KR")}건 · {fmtSize(b.size_bytes)}
                </span>
                <button type="button" onClick={() => downloadTenantBackup(b)} className="font-semibold text-blue hover:underline">
                  내려받기 (.json.gz)
                </button>
              </div>
            ))}
          </div>
          <div className="mt-1 text-[10.5px] text-slate-400">
            백업에는 학생 개인정보가 들어 있습니다. 내려받기도 감사 로그에 기록됩니다.
          </div>
        </div>
      )}
    </SectionCard>
  );
}
