import { PageHeader } from "@/components/common/page-header";
import { CalendarBoard } from "@/components/calendar/calendar-board";

export default function CalendarPage() {
  return (
    <>
      <PageHeader
        title="업무 캘린더"
        subtitle="국제처 공동 할 일 · 인증 마감·비자·법령 일정을 한 화면에서 관리합니다"
      />
      <CalendarBoard />
    </>
  );
}
