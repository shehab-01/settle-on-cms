"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useTenantHref } from "@/hooks/use-tenant";
import { deleteDraft, promoteYear } from "@/lib/api/tenant";
import { openYear } from "@/lib/eval-year";
import { useAuthStore } from "@/stores/auth-store";

import { CheckList, message, Tick, useYearCheck, WarningTicks } from "./year-check";

/** 초안을 진행 중으로 올리기 (WO-Y9) with its conditions, and 초안 삭제 (WO-Y10); wireframe v4 H. On 종합 판정 and on 대학
 * 기준 설정 while the 초안 is on the screen. */
export function DraftPanel({ year }: { year: number }) {
  const checking = useYearCheck(year);
  const canManage = useAuthStore((s) => s.canManageUsers);
  const toTenant = useTenantHref();
  const [asking, setAsking] = React.useState<"promote" | "delete" | null>(null);

  return (
    <div>
      <CheckList
        checking={checking}
        action="진행 중으로 올릴"
        extra={(item) =>
          item.key === "previous_open" ? (
            <button
              type="button"
              onClick={() => openYear(null, toTenant("/dashboard/settings"))}
              className="text-[11.5px] font-semibold text-blue hover:underline"
            >
              {year - 1}년으로 이동해 마감하기 ›
            </button>
          ) : undefined
        }
      />
      {checking.found?.ready && checking.warnings.length > 0 && (
        <div className="mt-2 space-y-1.5">
          <WarningTicks checking={checking} action="올립니다." disabled={asking !== null} />
        </div>
      )}
      <p className="mt-2 text-[11.5px] font-medium leading-relaxed text-slate-500">
        올리면 &ldquo;초안&rdquo; 표시가 사라지고 {year}년이 학교의 현재 평가연도가 됩니다. 입력한 값과 소명은 그대로 이어집니다.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={() => setAsking("delete")} disabled={!canManage}>
          초안 삭제
        </Button>
        <Button size="sm" onClick={() => setAsking("promote")} disabled={!canManage || !checking.passed}>
          진행 중으로 올리기{checking.found && !checking.found.ready ? " (조건 미충족)" : ""}
        </Button>
        {!canManage && <span className="text-[11.5px] font-semibold text-slate-400">초안 삭제와 올리기는 관리자만 할 수 있습니다.</span>}
      </div>

      {asking === "promote" && (
        <Confirm
          title={`${year} 평가연도를 진행 중으로 올립니다`}
          button="진행 중으로 올리기"
          busyText="올리는 중…"
          onClose={() => setAsking(null)}
          run={async () => {
            await promoteYear(
              year,
              checking.warnings.map((w) => w.key),
            );
            openYear(null);
          }}
        >
          <p>
            모든 사용자의 화면이 {year}년으로 열립니다. {year - 1}년은 마감된 채로 화면 위의 평가연도에서 볼 수 있습니다.
          </p>
          <p>
            다시 초안으로 되돌릴 수는 없습니다. 잘못 올린 파일은 엑셀 업로드의 업로드 이력에서 가장 최근 업로드 1건만 취소할 수 있습니다.
          </p>
        </Confirm>
      )}
      {asking === "delete" && (
        <Confirm
          title={`${year} 초안을 삭제할까요?`}
          button="초안 삭제"
          busyText="백업하고 삭제하는 중…"
          destructive
          confirm={`${year} 초안의 자료를 모두 지웁니다.`}
          onClose={() => setAsking(null)}
          run={async () => {
            await deleteDraft(year);
            openYear(null);
          }}
        >
          <p>
            {year}년에 올린 자료, 소명·증빙, 공시값과 설정을 모두 지웁니다. {year - 1}년 자료와 비자·상담·민원 기록은 그대로입니다.
          </p>
          <p>지우기 전에 자동으로 백업하고 감사 로그에 기록합니다. 화면에서는 되돌릴 수 없습니다.</p>
        </Confirm>
      )}
    </div>
  );
}

function Confirm({
  title,
  button,
  busyText,
  destructive,
  confirm,
  onClose,
  run,
  children,
}: {
  title: string;
  button: string;
  busyText: string;
  destructive?: boolean;
  /** a tick to give first */
  confirm?: string;
  onClose: () => void;
  run: () => Promise<void>;
  children: React.ReactNode;
}) {
  const [sure, setSure] = React.useState(!confirm);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function go() {
    setBusy(true);
    setError(null);
    try {
      await run();
    } catch (e) {
      setError(message(e, "처리하지 못했습니다."));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent className="sm:max-w-[460px]">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <div className="space-y-3 text-[12px] leading-[1.7] text-slate-700">
          {children}
          {confirm && (
            <Tick checked={sure} disabled={busy} onChange={setSure}>
              {confirm}
            </Tick>
          )}
          {error && <p className="font-semibold text-red">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" onClick={onClose} disabled={busy}>
            닫기
          </Button>
          <Button size="sm" variant={destructive ? "destructive" : "default"} onClick={go} disabled={!sure || busy}>
            {busy ? busyText : button}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
