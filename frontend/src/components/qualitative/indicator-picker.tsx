"use client";

import * as React from "react";
import { ChevronDown } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { QualPill } from "@/components/qualitative/state";
import type { QualIndicator } from "@/lib/api/qualitative";

/** The 드롭다운 of the six 정성 지표, each with its state. */
export function IndicatorPicker({
  indicators,
  code,
  onPick,
}: {
  indicators: QualIndicator[];
  code: string;
  onPick: (code: string) => void;
}) {
  const current = indicators.find((i) => i.code === code)!;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label="정성 지표 선택"
        className="flex w-full max-w-[560px] items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-left text-[13px] font-semibold text-slate-800 hover:border-blue"
      >
        <span className="flex-1">
          {current.no}. {current.name}
        </span>
        <QualPill of={current} className="shrink-0" />
        <ChevronDown className="size-4 shrink-0 text-slate-400" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-(--radix-dropdown-menu-trigger-width) min-w-[280px]">
        <DropdownMenuRadioGroup value={code} onValueChange={onPick}>
          {indicators.map((i) => (
            <DropdownMenuRadioItem key={i.code} value={i.code} className="py-2 text-[12.5px] font-medium">
              <span className="flex-1">
                {i.no}. {i.name}
              </span>
              <QualPill of={i} className="shrink-0" />
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
