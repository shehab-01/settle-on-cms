"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { InviteResult } from "@/components/users/invite-result";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  getTenants,
  createTenant,
  getTenantUsers,
  resendTenantInvite,
  SCHOOL_TYPE_LABELS,
  REGION_LABELS,
  CERT_LABELS,
  type TenantSummary,
} from "@/lib/api/operator";
import { ROLE_LABELS, ROLE_TONE, STATUS_LABELS, STATUS_TONE } from "@/data/users";
import type { InviteOutcome, ManagedUser } from "@/types/user";

export default function Page() {
  const [tenants, setTenants] = React.useState<TenantSummary[]>([]);
  const [addOpen, setAddOpen] = React.useState(false);
  const [usersOf, setUsersOf] = React.useState<TenantSummary | null>(null);

  const refresh = React.useCallback(() => {
    getTenants()
      .then(setTenants)
      .catch(() => setTenants([]));
  }, []);

  React.useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <>
      <div className="mb-4 flex items-end justify-between">
        <div>
          <h1 className="text-lg font-extrabold tracking-[-.3px]">대학(테넌트) 관리</h1>
          <p className="mt-0.5 text-xs text-slate-500">
            전체 대학 온보딩 · 기준정보 · 사용자 현황 (플랫폼 운영자)
          </p>
        </div>
        <Dialog open={addOpen} onOpenChange={setAddOpen}>
          <DialogTrigger asChild>
            <Button size="sm">＋ 대학 추가</Button>
          </DialogTrigger>
          {addOpen && <TenantForm onCreated={refresh} onClose={() => setAddOpen(false)} />}
        </Dialog>
      </div>

      <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr className="[&>th]:whitespace-nowrap [&>th]:border-b [&>th]:border-slate-200 [&>th]:px-3.5 [&>th]:py-2.5 [&>th]:text-left [&>th]:text-[10.5px] [&>th]:font-bold [&>th]:uppercase [&>th]:tracking-[.04em] [&>th]:text-slate-400">
              <th>대학</th>
              <th>유형</th>
              <th>지역</th>
              <th>인증상태</th>
              <th>재적수</th>
              <th>사용자</th>
              <th>학생(업로드)</th>
              <th>관리</th>
            </tr>
          </thead>
          <tbody>
            {tenants.map((t) => (
              <tr
                key={t.id}
                className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:px-3.5 [&>td]:py-2.5 [&>td]:align-middle [&>td]:font-medium [&>td]:text-slate-600 last:[&>td]:border-b-0"
              >
                <td>
                  <span className="font-bold text-slate-800">{t.name}</span>
                  <span className="ml-1.5 text-slate-400">{t.slug}</span>
                </td>
                <td>{SCHOOL_TYPE_LABELS[t.school_type] ?? t.school_type}</td>
                <td>{REGION_LABELS[t.region] ?? t.region}</td>
                <td>
                  <Pill tone={t.certification_status === "CERTIFIED" ? "green" : "slate"}>
                    {CERT_LABELS[t.certification_status] ?? t.certification_status}
                  </Pill>
                </td>
                <td>{t.enrollment_count.toLocaleString()}명</td>
                <td>{t.user_count}명</td>
                <td>{t.student_count.toLocaleString()}명</td>
                <td>
                  <button
                    type="button"
                    onClick={() => setUsersOf(t)}
                    className="rounded-[7px] bg-blue-lt px-[11px] py-[5px] text-[10.5px] font-bold text-blue hover:bg-blue-md"
                  >
                    사용자 보기
                  </button>
                </td>
              </tr>
            ))}
            {tenants.length === 0 && (
              <tr>
                <td colSpan={8} className="px-3.5 py-10 text-center text-slate-400">
                  등록된 대학이 없습니다.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <Dialog open={!!usersOf} onOpenChange={(o) => !o && setUsersOf(null)}>
        {usersOf && <TenantUsers tenant={usersOf} />}
      </Dialog>
    </>
  );
}

const SCHOOL_TYPES = ["4YEAR", "COLLEGE", "GRAD_SCHOOL"];
const REGIONS = ["METRO", "NON_METRO"];
const CERTS = ["CERTIFIED", "NOT_CERTIFIED"];

function TenantForm({ onCreated, onClose }: { onCreated: () => void; onClose: () => void }) {
  const [name, setName] = React.useState("");
  const [slug, setSlug] = React.useState("");
  const [adminEmail, setAdminEmail] = React.useState("");
  const [schoolType, setSchoolType] = React.useState(SCHOOL_TYPES[0]);
  const [region, setRegion] = React.useState(REGIONS[0]);
  const [cert, setCert] = React.useState(CERTS[0]);
  const [enrollment, setEnrollment] = React.useState("0");
  const [tuition, setTuition] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [result, setResult] = React.useState<{ email: string; outcome: InviteOutcome } | null>(
    null,
  );

  async function submit() {
    if (!name.trim() || !slug.trim() || !adminEmail.trim()) {
      setError("대학명, slug, 관리자 이메일을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const created = await createTenant({
        name: name.trim(),
        slug: slug.trim(),
        admin_email: adminEmail.trim().toLowerCase(),
        school_type: schoolType,
        region,
        certification_status: cert,
        enrollment_count: Number(enrollment) || 0,
        domestic_avg_net_tuition: tuition.trim() ? Number(tuition) : null,
      });
      setResult({ email: adminEmail.trim().toLowerCase(), outcome: created.invite });
      onCreated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "생성에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  const labeledSelect = (
    label: string,
    value: string,
    setValue: (v: string) => void,
    opts: string[],
    labels: Record<string, string>,
  ) => (
    <div className="grid gap-1.5">
      <Label className="text-xs font-semibold text-slate-500">{label}</Label>
      <Select value={value} onValueChange={setValue}>
        <SelectTrigger className="h-8 text-sm">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {opts.map((o) => (
            <SelectItem key={o} value={o} className="text-xs">
              {labels[o]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );

  if (result) {
    return (
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>대학 생성 완료</DialogTitle>
        </DialogHeader>
        <InviteResult email={result.email} outcome={result.outcome} />
        <DialogFooter>
          <Button onClick={onClose}>확인</Button>
        </DialogFooter>
      </DialogContent>
    );
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>대학 온보딩</DialogTitle>
      </DialogHeader>

      <div className="grid gap-3.5">
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">대학명</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="예: 한국대학교" />
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">slug (URL 식별자)</Label>
            <Input
              value={slug}
              onChange={(e) => setSlug(e.target.value.toLowerCase())}
              placeholder="예: hanguk"
            />
          </div>
        </div>

        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">대학 관리자 이메일</Label>
          <Input
            type="email"
            value={adminEmail}
            onChange={(e) => setAdminEmail(e.target.value)}
            placeholder="admin@univ.ac.kr"
          />
          <p className="text-[11px] text-slate-400">
            이 이메일로 초대 링크가 발송됩니다. 비밀번호를 설정하면 대학 관리자 계정이 활성화됩니다.
          </p>
        </div>

        <div className="grid grid-cols-3 gap-3">
          {labeledSelect("학교 유형", schoolType, setSchoolType, SCHOOL_TYPES, SCHOOL_TYPE_LABELS)}
          {labeledSelect("소재지", region, setRegion, REGIONS, REGION_LABELS)}
          {labeledSelect("인증상태", cert, setCert, CERTS, CERT_LABELS)}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">재적 외국인학생 수</Label>
            <Input
              type="number"
              min={0}
              value={enrollment}
              onChange={(e) => setEnrollment(e.target.value)}
            />
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">국내학생 평균 순등록금</Label>
            <Input
              type="number"
              min={0}
              value={tuition}
              onChange={(e) => setTuition(e.target.value)}
              placeholder="선택 (예: 4000000)"
            />
          </div>
        </div>

        {error && <p className="text-xs font-medium text-red">{error}</p>}
      </div>

      <DialogFooter>
        <Button onClick={submit} disabled={saving}>
          {saving ? "생성 중…" : "대학 생성"}
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}

function TenantUsers({ tenant }: { tenant: TenantSummary }) {
  const [users, setUsers] = React.useState<ManagedUser[] | null>(null);
  const [resent, setResent] = React.useState<{ email: string; outcome: InviteOutcome } | null>(
    null,
  );
  const [error, setError] = React.useState<string | null>(null);

  function onResend(u: ManagedUser) {
    setError(null);
    setResent(null);
    resendTenantInvite(tenant.id, u.id)
      .then((outcome) => setResent({ email: u.email, outcome }))
      .catch((e) => setError(e instanceof Error ? e.message : "재발송에 실패했습니다."));
  }

  React.useEffect(() => {
    getTenantUsers(tenant.id)
      .then(setUsers)
      .catch(() => setUsers([]));
  }, [tenant.id]);

  return (
    <DialogContent className="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>
          {tenant.name}
          <span className="ml-2 text-sm font-normal text-slate-400">사용자 계정</span>
        </DialogTitle>
      </DialogHeader>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr className="[&>th]:border-b [&>th]:border-slate-200 [&>th]:pb-2 [&>th]:pr-3 [&>th]:text-left [&>th]:text-[10.5px] [&>th]:font-bold [&>th]:uppercase [&>th]:tracking-[.04em] [&>th]:text-slate-400">
              <th>이름</th>
              <th>이메일</th>
              <th>역할</th>
              <th>상태</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {(users ?? []).map((u) => (
              <tr
                key={u.id}
                className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-2 [&>td]:pr-3 last:[&>td]:border-b-0"
              >
                <td className="font-semibold text-slate-800">{u.name}</td>
                <td className="text-slate-500">{u.email}</td>
                <td>
                  <Pill tone={ROLE_TONE[u.role]}>{ROLE_LABELS[u.role]}</Pill>
                </td>
                <td>
                  <Pill tone={STATUS_TONE[u.status]}>{STATUS_LABELS[u.status]}</Pill>
                </td>
                <td className="text-right">
                  {!u.passwordSet && u.status !== "inactive" && (
                    <button
                      type="button"
                      onClick={() => onResend(u)}
                      className="whitespace-nowrap rounded-[7px] bg-slate-100 px-[11px] py-[5px] text-[10.5px] font-bold text-slate-600 hover:bg-slate-200"
                    >
                      초대 재발송
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {users !== null && users.length === 0 && (
              <tr>
                <td colSpan={5} className="py-8 text-center text-slate-400">
                  사용자 계정이 없습니다.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {error && <p className="text-xs font-medium text-red">{error}</p>}
      {resent && <InviteResult email={resent.email} outcome={resent.outcome} />}
    </DialogContent>
  );
}
