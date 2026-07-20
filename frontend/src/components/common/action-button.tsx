import * as React from "react";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { cn } from "@/lib/utils";

type Variant = "primary" | "secondary";

const VARIANT: Record<Variant, string> = {
  primary: "bg-blue-lt text-blue hover:bg-blue-md",
  secondary: "bg-slate-100 text-slate-600 hover:bg-slate-200",
};

const base =
  "inline-flex items-center rounded-[7px] px-[11px] py-[6px] text-[10.5px] font-bold transition-colors";

type CommonProps = {
  variant?: Variant;
  className?: string;
  children: React.ReactNode;
};

export function ActionButton({
  href,
  onClick,
  variant = "primary",
  className,
  children,
}: CommonProps & {
  href?: string;
  onClick?: () => void;
}) {
  const cls = cn(base, VARIANT[variant], className);
  if (href) {
    return (
      <Link href={href} className={cls}>
        {children}
      </Link>
    );
  }
  return (
    <button type="button" onClick={onClick} className={cls}>
      {children}
    </button>
  );
}
