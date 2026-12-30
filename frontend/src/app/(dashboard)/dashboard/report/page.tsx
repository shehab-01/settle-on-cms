"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { TRACK_LABEL } from "@/components/ieqas/format";
import { LoadState, schoolLine, useSchool } from "@/components/ieqas/indicator-shell";
import { ReportCards } from "@/components/ieqas/report-card";
import { ReportValues } from "@/components/ieqas/report-values";
import { TrackTabs, useTrack } from "@/components/ieqas/track-tabs";

/** 보고서 생성 (WO-33, 7-1 and 7-2): the only place where the files for the 재단 are made. What the values are and how
 * they are judged stays on 종합 판정. */
export default function Page() {
  return (
    <React.Suspense fallback={<LoadState error={null} loading />}>
      <Reports />
    </React.Suspense>
  );
}

function Reports() {
  const [config] = useSchool();
  const track = useTrack(config);
  const { shown } = track;
  return (
    <>
      <PageHeader
        title={`보고서 생성${shown ? ` · ${TRACK_LABEL[shown]}` : ""}`}
        subtitle={schoolLine(config)}
        breadcrumb={["보고서", "보고서 생성"]}
      />
      <TrackTabs {...track}>트랙별로 보고서를 만듭니다.</TrackTabs>
      {shown ? (
        <div key={shown} className="flex flex-col gap-4 pb-16">
          <ReportValues track={shown} />
          <ReportCards track={shown} />
        </div>
      ) : (
        <LoadState error={null} loading />
      )}
    </>
  );
}
