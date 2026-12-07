"use client";

import * as React from "react";
import { useParams } from "next/navigation";
import { ChevronLeft } from "lucide-react";

import { TenantLink as Link } from "@/components/common/tenant-link";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { EmptyState } from "@/components/common/empty-state";
import { UserDetailActions } from "@/components/users/user-detail-actions";
import { getUser } from "@/lib/api/users";
import { ROLE_LABELS, ROLE_TONE } from "@/data/users";
import type { UserDetail } from "@/types/user";

export default function Page() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const [user, setUser] = React.useState<UserDetail | null | undefined>(undefined);

  React.useEffect(() => {
    if (!id) return;
    getUser(id)
      .then(setUser)
      .catch(() => setUser(null));
  }, [id]);

  if (user === undefined) {
    return <PageHeader title="불러오는 중…" breadcrumb={["사용자 관리", "상세"]} />;
  }

  if (!user) {
    return (
      <>
        <PageHeader title="사용자를 찾을 수 없습니다" breadcrumb={["사용자 관리", "상세"]} />
        <Link href="/dashboard/users" className="text-xs font-bold text-blue hover:underline">
          ← 목록으로 돌아가기
        </Link>
      </>
    );
  }

  return (
    <>
      <Link
        href="/dashboard/users"
        className="mb-2 inline-flex items-center gap-1 text-[11.5px] font-bold text-slate-400 hover:text-slate-600"
      >
        <ChevronLeft className="size-3.5" /> 사용자 관리
      </Link>

      <PageHeader
        title={user.name}
        subtitle={`${user.office} · ${user.email}`}
        right={
          <div className="flex items-center gap-2">
            <Pill tone={ROLE_TONE[user.role]}>{ROLE_LABELS[user.role]}</Pill>
            <UserDetailActions
              id={user.id}
              email={user.email}
              initialRole={user.role}
              initialStatus={user.status}
              passwordSet={user.passwordSet}
            />
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_1fr]">
        <SectionCard title="계정 정보">
          {[
            ["이메일", user.email],
            ["소속", user.office],
            ["연락처", user.phone],
            ["역할", ROLE_LABELS[user.role]],
            ["가입일", user.createdAt],
            ["최근 로그인", user.lastLogin],
          ].map(([label, value]) => (
            <div
              key={label}
              className="flex justify-between border-b border-slate-100 py-2 text-xs last:border-none"
            >
              <span className="font-semibold text-slate-400">{label}</span>
              <span className="text-right font-bold text-slate-800">{value}</span>
            </div>
          ))}
        </SectionCard>

        <div className="min-w-0">
          <SectionCard title="활동 로그" className="mb-4">
            {user.activities.length === 0 ? (
              <EmptyState icon="−" title="활동 내역이 없습니다" />
            ) : (
              user.activities.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between border-b border-slate-100 py-[9px] text-xs last:border-none"
                >
                  <span className="font-medium text-slate-600">{a.action}</span>
                  <span className="font-medium text-slate-400">{a.datetime}</span>
                </div>
              ))
            )}
          </SectionCard>

          {user.loginHistory.length > 0 && (
            <SimpleTable
              title="로그인 이력"
              columns={["일시", "IP", "기기"]}
              rows={user.loginHistory.map((l) => [l.datetime, l.ip, l.device])}
            />
          )}
        </div>
      </div>
    </>
  );
}
