import { PageHeader } from "@/components/common/page-header";
import { Notice } from "@/components/common/notice";
import { UsersTable } from "@/components/users/users-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="사용자 관리"
        subtitle="국제처 구성원 계정 · 역할 · 승인 관리"
      />
      <UsersTable />
      <Notice tone="info">
        신규 가입자는 최고관리자 또는 관리자의 승인 후 활성화됩니다. 역할 변경 및
        계정 활성/비활성은 관리 권한이 있는 사용자만 수행할 수 있습니다.
      </Notice>
    </>
  );
}
