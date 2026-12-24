"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { useTenantHref } from "@/hooks/use-tenant";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogTrigger,
} from "@/components/ui/dialog";
import { DataTable, type Column } from "@/components/common/data-table";
import { getStudentList, createStudent, type StudentBasic } from "@/lib/api/students";
import { StudentBasicForm } from "@/components/student/student-basic-form";
import { useUIStore } from "@/stores/ui-store";
import type { StudentListRow } from "@/types/student";
import { cn } from "@/lib/utils";
import { useClosedYear } from "@/stores/year-store";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "학과" },
  { header: "지도교수" },
  { header: "담당자" },
  { header: "최근 상담일" },
  { header: "최근 로그인일" },
  { header: "위험점수" },
];

const RISK_TONE: Record<StudentListRow["riskTone"], string> = {
  high: "bg-red-lt text-red border-red-md",
  mid: "bg-amber-lt text-amber-ink border-[#F5D78A]",
  low: "bg-green-lt text-green border-[#B9E6C2]",
};

export function StudentsTable() {
  const [rows, setRows] = React.useState<StudentListRow[]>([]);
  const closed = useClosedYear() !== null;
  const [query, setQuery] = React.useState("");
  const [addOpen, setAddOpen] = React.useState(false);
  const openStudent = useUIStore((s) => s.openStudent);
  const openRisk = useUIStore((s) => s.openRisk);
  const router = useRouter();
  const toTenant = useTenantHref();

  React.useEffect(() => {
    getStudentList().then(setRows);
  }, []);

  const filtered = rows.filter((r) => {
    const q = query.trim();
    if (q && !r.id.includes(q) && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <>
      <div className="mb-[14px] flex flex-wrap items-center gap-[9px]">
        <Select defaultValue="all">
          <SelectTrigger className="w-auto min-w-[130px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">전체 학적상태</SelectItem>
            <SelectItem value="enrolled" className="text-xs">재학</SelectItem>
            <SelectItem value="leave" className="text-xs">휴학</SelectItem>
          </SelectContent>
        </Select>
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="학번 또는 이름 검색"
          className="min-w-[170px] flex-1 text-xs"
        />
        <Dialog open={addOpen} onOpenChange={setAddOpen}>
          <DialogTrigger asChild>
            <Button size="sm" disabled={closed}>＋ 학생 추가</Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-2xl">
            <StudentBasicForm
              mode="create"
              onSubmit={async (body) => {
                const created = await createStudent(body as StudentBasic);
                router.push(toTenant(`/dashboard/students/${created.id}`));
                return created;
              }}
              onDone={() => setAddOpen(false)}
            />
          </DialogContent>
        </Dialog>
      </div>

      <DataTable
        columns={COLUMNS}
        rows={filtered}
        renderRow={(r) => (
          <>
            <td>
              <Link
                href={`/dashboard/students/${r.id}`}
                className="font-semibold text-blue hover:underline"
              >
                {r.id}
              </Link>
            </td>
            <td>
              <button
                onClick={() => openStudent(r.id)}
                className="font-bold text-slate-800 hover:text-blue"
              >
                {r.name}
              </button>
            </td>
            <td>{r.nation}</td>
            <td>{r.dept}</td>
            <td>{r.prof}</td>
            <td>{r.staff}</td>
            <td>{r.lastCounsel}</td>
            <td>{r.lastLogin}</td>
            <td>
              <button
                onClick={() => openRisk(r.id)}
                className={cn(
                  "inline-flex items-center gap-[5px] rounded-full border px-[10px] py-[3px] text-xs font-extrabold transition hover:brightness-95",
                  RISK_TONE[r.riskTone],
                )}
              >
                {r.score}점 ›
              </button>
            </td>
          </>
        )}
      />
    </>
  );
}
