import * as React from "react";

import { cn } from "@/lib/utils";

export function FormField({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("flex flex-col gap-[5px]", className)}>
      <label className="text-[11px] font-bold text-slate-500">{label}</label>
      {children}
    </div>
  );
}
