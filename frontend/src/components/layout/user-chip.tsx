import { Avatar, AvatarFallback } from "@/components/ui/avatar";

type UserChipProps = {
  initial: string;
  name: string;
  role: string;
};

export function UserChip({ initial, name, role }: UserChipProps) {
  return (
    <div className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 py-[5px] pl-[6px] pr-[14px]">
      <Avatar className="size-6">
        <AvatarFallback className="bg-slate-700 text-[11px] font-bold text-white">
          {initial}
        </AvatarFallback>
      </Avatar>
      <span className="text-xs font-semibold text-slate-700">{name}</span>
      <span className="rounded-full bg-blue-lt px-[9px] py-[2px] text-[10.5px] font-bold text-blue">
        {role}
      </span>
    </div>
  );
}
