"use client";

import * as React from "react";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { getStudentRisk } from "@/lib/api/students";
import { useUIStore } from "@/stores/ui-store";
import type { StudentRisk } from "@/types/student";

export function RiskScoreModal() {
  const id = useUIStore((s) => s.riskStudentId);
  const closeRisk = useUIStore((s) => s.closeRisk);
  const [risk, setRisk] = React.useState<StudentRisk | null>(null);

  React.useEffect(() => {
    if (!id) return;
    let active = true;
    getStudentRisk(id).then((r) => {
      if (active) setRisk(r);
    });
    return () => {
      active = false;
    };
  }, [id]);

  return (
    <Dialog open={!!id} onOpenChange={(o) => !o && closeRisk()}>
      <DialogContent className="w-[420px] max-w-[92vw]">
        <DialogHeader>
          <DialogTitle className="text-[13.5px] font-bold text-slate-800">
            {risk ? `${risk.name} (${risk.id}) — 위험점수 ${risk.score}점` : "위험점수"}
          </DialogTitle>
        </DialogHeader>
        <div>
          {risk?.reasons.map((r, i) => (
            <div
              key={i}
              className="flex items-center gap-2 border-b border-slate-100 py-[9px] text-xs font-medium text-slate-600 last:border-none"
            >
              <span className="size-[7px] shrink-0 rounded-full" style={{ background: r.color }} />
              {r.label}
            </div>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
