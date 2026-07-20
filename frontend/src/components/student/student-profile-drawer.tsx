"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { LineChartMini } from "@/components/common/charts";
import { EmptyState } from "@/components/common/empty-state";
import { Pill } from "@/components/common/pill";
import { getStudentProfile } from "@/lib/api/students";
import { useTenantHref } from "@/hooks/use-tenant";
import { useUIStore } from "@/stores/ui-store";
import type { StudentProfile } from "@/types/student";
import { cn } from "@/lib/utils";

const TREND_LABELS = ["-5개월", "-4개월", "-3개월", "-2개월", "-1개월", "현재"];

const TABS = [
  { id: "basic", label: "기본정보" },
  { id: "visa", label: "비자이력" },
  { id: "counsel", label: "상담이력" },
  { id: "risktrend", label: "위험점수 추이" },
  { id: "topik", label: "TOPIK" },
  { id: "lawedu", label: "법령교육" },
  { id: "docs", label: "제출서류" },
  { id: "alerts", label: "알림발송 이력" },
] as const;

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between border-b border-slate-100 py-2 text-xs last:border-none">
      <span className="font-semibold text-slate-400">{label}</span>
      <span className="text-right font-bold text-slate-800">{children}</span>
    </div>
  );
}

function scoreColor(score: number) {
  if (score >= 70) return "text-red";
  if (score >= 40) return "text-amber-ink";
  return "text-green";
}

export function StudentProfileDrawer() {
  const studentId = useUIStore((s) => s.drawerStudentId);
  const closeStudent = useUIStore((s) => s.closeStudent);
  const router = useRouter();
  const toTenant = useTenantHref();

  const [profile, setProfile] = React.useState<StudentProfile | null>(null);
  const [tab, setTab] = React.useState<string>("basic");

  React.useEffect(() => {
    if (!studentId) return;
    setTab("basic");
    let active = true;
    getStudentProfile(studentId).then((p) => {
      if (active) setProfile(p);
    });
    return () => {
      active = false;
    };
  }, [studentId]);

  function navTo(href: string) {
    closeStudent();
    router.push(toTenant(href));
  }

  const trendData =
    profile?.riskTrend.map((v, i) => ({ label: TREND_LABELS[i] ?? String(i), value: v })) ?? [];

  return (
    <Sheet open={!!studentId} onOpenChange={(o) => !o && closeStudent()}>
      <SheetContent side="right" className="flex w-[440px] max-w-[92vw] flex-col gap-0 p-0">
        {profile ? (
          <>
            {/* head */}
            <div className="shrink-0 border-b border-slate-100 px-[22px] pb-[14px] pt-5">
              <SheetTitle asChild>
                <div className="text-[17px] font-extrabold tracking-tight text-slate-900">
                  {profile.name}
                </div>
              </SheetTitle>
              <div className="mt-[3px] text-[11.5px] font-semibold text-slate-400">
                {profile.dept} · {profile.nation}
              </div>

              <Tabs value={tab} onValueChange={setTab} className="mt-[14px]">
                <TabsList className="h-auto w-full justify-start gap-0.5 overflow-x-auto rounded-none bg-transparent p-0">
                  {TABS.map((t) => (
                    <TabsTrigger
                      key={t.id}
                      value={t.id}
                      className={cn(
                        "shrink-0 whitespace-nowrap rounded-none border-b-2 border-transparent px-[11px] py-2 text-[11px] font-bold text-slate-400 shadow-none",
                        "data-[state=active]:border-blue data-[state=active]:bg-transparent data-[state=active]:text-blue data-[state=active]:shadow-none",
                      )}
                    >
                      {t.label}
                    </TabsTrigger>
                  ))}
                </TabsList>
              </Tabs>
            </div>

            {/* body */}
            <ScrollArea className="flex-1">
              <Tabs value={tab} className="px-[22px] pb-8 pt-[18px]">
                <TabsContent value="basic" className="mt-0">
                  <Field label="학번">{profile.id}</Field>
                  <Field label="국적">{profile.nation}</Field>
                  <Field label="학과">{profile.dept}</Field>
                  <Field label="지도교수">{profile.prof}</Field>
                  <Field label="담당자">{profile.staff}</Field>
                  <Field label="학적상태">재학</Field>
                  <Field label="위험점수">
                    <span className={scoreColor(profile.score)}>{profile.score}점</span>
                  </Field>
                </TabsContent>

                <TabsContent value="visa" className="mt-0">
                  <Field label="현재 비자유형">{profile.visa}</Field>
                  <Field label="체류만료일">{profile.visaExp}</Field>
                  {profile.visaHistory.map((v, i) => (
                    <Field key={i} label={v.d}>
                      {v.e}
                    </Field>
                  ))}
                </TabsContent>

                <TabsContent value="counsel" className="mt-0">
                  {profile.counsel.length === 0 ? (
                    <EmptyState icon="−" title="상담 이력이 없습니다" />
                  ) : (
                    profile.counsel.map((c, i) => (
                      <Field key={i} label={c.d}>
                        {c.e}
                      </Field>
                    ))
                  )}
                </TabsContent>

                <TabsContent value="risktrend" className="mt-0">
                  <LineChartMini data={trendData} color="var(--red)" height={200} />
                  <div className="mt-3 rounded-md border-l-[3px] border-blue bg-blue-lt px-[14px] py-[10px] text-xs font-medium text-blue">
                    최근 6개월 위험점수 변화 추이입니다.
                  </div>
                </TabsContent>

                <TabsContent value="topik" className="mt-0">
                  <Field label="현재 등급">{profile.topikGrade}</Field>
                  <Field label="요구 등급">{profile.topikReq}</Field>
                  <Field label="최근 응시일">{profile.topikDate}</Field>
                </TabsContent>

                <TabsContent value="lawedu" className="mt-0">
                  <Field label="이수 여부">
                    <Pill tone={profile.laweduStatus === "이수완료" ? "green" : "red"}>
                      {profile.laweduStatus}
                    </Pill>
                  </Field>
                  <Field label="최근 안내일">{profile.laweduDate}</Field>
                </TabsContent>

                <TabsContent value="docs" className="mt-0">
                  {profile.docs.length === 0 ? (
                    <EmptyState icon="−" title="제출서류가 없습니다" />
                  ) : (
                    profile.docs.map((d, i) => (
                      <Field key={i} label={d.n}>
                        <Pill tone="green">{d.s}</Pill>
                      </Field>
                    ))
                  )}
                </TabsContent>

                <TabsContent value="alerts" className="mt-0">
                  {profile.alerts.length === 0 ? (
                    <EmptyState icon="−" title="발송 이력이 없습니다" />
                  ) : (
                    profile.alerts.map((a, i) => (
                      <Field key={i} label={a.d}>
                        {a.t}
                      </Field>
                    ))
                  )}
                </TabsContent>
              </Tabs>
            </ScrollArea>

            {/* foot */}
            <div className="flex shrink-0 gap-2 border-t border-slate-100 px-[22px] py-[14px]">
              <button
                onClick={closeStudent}
                className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 hover:bg-slate-200"
              >
                닫기
              </button>
              <button
                onClick={() => navTo("/dashboard/operations/counsel")}
                className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 hover:bg-slate-200"
              >
                상담 예약
              </button>
              <button
                onClick={() => navTo("/dashboard/illegal-stay/alert")}
                className="ml-auto rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white hover:opacity-90"
              >
                메시지 발송
              </button>
            </div>
          </>
        ) : (
          <div className="p-8">
            <SheetTitle className="sr-only">학생 프로필</SheetTitle>
            <div className="text-sm text-slate-400">불러오는 중…</div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
