import * as React from "react";

import { YearSelect } from "@/components/layout/year-select";
import { cn } from "@/lib/utils";

type PageHeaderProps = {
  title: string;
  subtitle?: string;
  /** breadcrumb trail, e.g. ["불법체류율", "위험군 명단"] — last item is highlighted */
  breadcrumb?: string[];
  right?: React.ReactNode;
  className?: string;
};

export function PageHeader({
  title,
  subtitle,
  breadcrumb,
  right,
  className,
}: PageHeaderProps) {
  return (
    <div className={cn("mb-[18px]", className)}>
      {breadcrumb && breadcrumb.length > 0 && (
        <div className="mb-2 text-[11.5px] font-medium text-slate-400">
          {breadcrumb.map((crumb, i) => (
            <React.Fragment key={i}>
              {i > 0 && <span className="px-1">›</span>}
              <span
                className={
                  i === breadcrumb.length - 1 ? "font-bold text-blue" : undefined
                }
              >
                {crumb}
              </span>
            </React.Fragment>
          ))}
        </div>
      )}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-[19px] font-extrabold tracking-tight text-slate-900">
            {title}
          </h1>
          {subtitle && (
            <p className="mt-[3px] text-xs font-medium text-slate-400">{subtitle}</p>
          )}
        </div>
        <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">
          {right}
          <YearSelect />
        </div>
      </div>
    </div>
  );
}
