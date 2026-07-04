import { PageHeader } from "@/components/common/page-header";
import { TenantConfigForm } from "@/components/settings/tenant-config-form";

export default function Page() {
  return (
    <>
      <PageHeader
        title="대학 기준 설정"
        subtitle="Rule Engine 자동판정의 기준이 되는 tenant 속성"
      />
      <TenantConfigForm />
    </>
  );
}
