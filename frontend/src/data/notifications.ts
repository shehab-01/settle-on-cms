import type { Notification } from "@/types/student";

export const NOTIFICATIONS: Notification[] = [
  {
    id: "n1",
    text: "체류만료 D-30 학생 7명",
    time: "10분 전",
    dot: "var(--c-warning)",
    href: "/dashboard/illegal-stay/risk",
  },
  {
    id: "n2",
    text: "법령교육 마감 D-3",
    time: "1시간 전",
    dot: "var(--c-watch)",
    href: "/dashboard/law-education/list",
  },
  {
    id: "n3",
    text: "TOPIK 미충족 18명",
    time: "오늘 09:00",
    dot: "var(--c-watch)",
    href: "/dashboard/language/list",
  },
];
