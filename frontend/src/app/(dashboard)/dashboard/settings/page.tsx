import { PageHeader } from "@/components/common/page-header";
import { TenantConfigForm } from "@/components/settings/tenant-config-form";
import { DomesticForm } from "@/components/settings/domestic-form";
import { DeptMapForm } from "@/components/settings/dept-map-form";
import { IndicatorHistoryImport } from "@/components/settings/indicator-history-import";
import { DangerZone } from "@/components/settings/danger-zone";

export default function Page() {
  return (
    <>
      <PageHeader
        title="대학 기준 설정"
        subtitle="신청 트랙 · 학교 정보 · 기준일 옵션 · 규모 — 모든 지표 계산의 기준"
      />
      <TenantConfigForm />
      <DomesticForm />
      <DeptMapForm />
      <IndicatorHistoryImport />
      <DangerZone />
    </>
  );
}
