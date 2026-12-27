import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { FlowSteps } from "@/components/common/flow-steps";
import { UploadArea } from "@/components/upload/upload-area";

export default function Page() {
  return (
    <>
      <PageHeader
        title="엑셀 일괄 업로드"
        subtitle="보완 입력 데이터를 엑셀 파일로 일괄 등록합니다 · Phase 1-A 유일한 데이터 수집 경로"
      />

      <FlowSteps
        steps={[
          { label: "파일선택" },
          { label: "형식검증" },
          { label: "열 연결 확인" },
          { label: "행별검증" },
          { label: "미리보기" },
          { label: "확정업로드", tone: "blue" },
          { label: "DB반영 + 재계산", tone: "green" },
        ]}
      />

      <React.Suspense>
        <UploadArea />
      </React.Suspense>
    </>
  );
}
