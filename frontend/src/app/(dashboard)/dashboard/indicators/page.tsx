import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { MeterRow } from "@/components/common/meter-row";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";

function GroupLabel({ children, first }: { children: React.ReactNode; first?: boolean }) {
  return (
    <div
      className={
        "mb-[9px] text-[10px] font-bold uppercase tracking-[.07em] text-slate-400" +
        (first ? "" : " mt-4")
      }
    >
      {children}
    </div>
  );
}

export default function Page() {
  return (
    <>
      <PageHeader
        title="정량지표 5종 종합 현황"
        subtitle="통합 Rule Engine 기반 자동판정"
        breadcrumb={["정량지표", "5개 지표 종합"]}
      />
      <SectionCard title="지표별 달성 현황" action={<Pill tone="green">4 / 5 충족</Pill>}>
        <GroupLabel first>기본요건</GroupLabel>
        <MeterRow label="불법체류율" pct={90} value="1.8%" color="var(--amber)" valueColor="var(--amber-ink)" />

        <GroupLabel>핵심지표 (4개 중 3개 이상 충족)</GroupLabel>
        <MeterRow label="중도탈락률" pct={52} value="5.2%" color="var(--green)" />
        <MeterRow label="등록금부담률" pct={88} value="88%" color="var(--green)" />
        <MeterRow label="한국법령이수율" pct={90} value="72%" color="var(--green)" />
        <MeterRow label="공인언어능력(신입)" pct={76} value="38%" color="var(--amber)" valueColor="var(--amber-ink)" />
      </SectionCard>
      <Notice tone="info">
        좌측 메뉴에서 각 지표를 클릭하면 중간 사이드바에 대시보드 · 명단조회 · 알림발송 등 세부 메뉴가 펼쳐집니다.
      </Notice>
    </>
  );
}
