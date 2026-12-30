"use client";

import * as React from "react";
import { usePathname } from "next/navigation";
import { ChevronDown, ChevronRight, ShieldCheck } from "lucide-react";

import {
  primaryNav,
  activeGroupFromPath,
  type PrimaryItem,
  type PhaseBadge,
  type PrimarySection,
} from "@/config/navigation";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { setNavGroup, showNavGroup, useNavGroups } from "@/lib/nav-groups";
import { splitTenantPath } from "@/lib/tenant-path";
import { cn } from "@/lib/utils";

function PhaseBadgePill({ badge }: { badge: PhaseBadge }) {
  return (
    <span
      className={cn(
        "ml-1 rounded-full px-[7px] py-[1.5px] text-[9px] font-bold tracking-[.02em]",
        badge.tone === "phase-b"
          ? "bg-[#E0F4F8] text-[#0C7B93]"
          : "bg-purple-lt text-purple",
      )}
    >
      {badge.text}
    </span>
  );
}

type SectionHeadProps = {
  section: PrimarySection;
  open: boolean;
  first: boolean;
  /** the page on the screen is in this section */
  here: boolean;
  controls: string;
  onToggle: () => void;
};

/** The name of a section: a button when the section opens and closes (WO-34, 1), else a plain heading. */
function SectionHead({ section, open, first, here, controls, onToggle }: SectionHeadProps) {
  const { group, label, badge } = section;
  if (group) {
    return (
      <button
        type="button"
        aria-expanded={open}
        aria-controls={controls}
        onClick={onToggle}
        className={cn(
          "mt-1.5 flex w-full items-center px-[18px] py-[9px] text-left text-[12.5px] font-bold transition-colors hover:bg-slate-50",
          here && !open ? "text-blue" : "text-slate-800",
        )}
      >
        {label}
        <ChevronDown
          className={cn(
            "ml-auto size-[14px] shrink-0 text-slate-500 transition-transform duration-200 motion-reduce:transition-none",
            !open && "-rotate-90",
          )}
        />
      </button>
    );
  }
  return (
    <div
      className={cn(
        "px-[18px] pb-[7px] pt-4 text-[10px] font-bold uppercase tracking-[.08em] text-slate-400",
        first && "pt-0.5",
      )}
    >
      {label}
      {badge && <PhaseBadgePill badge={badge} />}
    </div>
  );
}

/** The menus of a section. Those of a group stand under its name on a thin line, and slide open and closed. */
function SectionItems({ id, group, open, slide, children }: {
  id: string;
  group: boolean;
  open: boolean;
  slide: boolean;
  children: React.ReactNode;
}) {
  if (!group) return <div id={id}>{children}</div>;
  return (
    <div
      id={id}
      inert={!open}
      className={cn(
        "grid",
        open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
        slide && "transition-[grid-template-rows,opacity] duration-200 ease-out motion-reduce:transition-none",
      )}
    >
      <div className="min-h-0 overflow-hidden">
        <div className="mb-1 ml-[22px] border-l border-slate-200">{children}</div>
      </div>
    </div>
  );
}

/** A menu's explanation, after 0.5 s on it (WO-34, 2). A menu without one is left as it is. */
function MenuTip({ text, children }: { text?: string; children: React.ReactElement }) {
  if (!text) return children;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent
        side="right"
        sideOffset={6}
        className="max-w-[250px] whitespace-normal break-keep rounded-lg bg-slate-800 px-3 py-2 text-[12px] font-medium leading-normal text-white"
      >
        {text}
      </TooltipContent>
    </Tooltip>
  );
}

type PrimarySidebarProps = {
  /** fired after any nav click — used to close the mobile sheet */
  onNavigate?: () => void;
  /** the start of the ids in it: the rail and the mobile sheet can be on the page together */
  idPrefix?: string;
};

export function PrimarySidebar({ onNavigate, idPrefix = "nav" }: PrimarySidebarProps) {
  // active-state compares the un-prefixed base, so /{slug}/dashboard/… matches
  // the same nav items as /dashboard/… . TenantLink handles re-adding the slug.
  const { base } = splitTenantPath(usePathname());
  const activeGroup = activeGroupFromPath(base);
  // only after a click: a page that loads with groups already open must not slide them
  const [slide, setSlide] = React.useState(false);

  function isItemActive(item: PrimaryItem): boolean {
    if (item.type === "link" || item.type === "cert") return base === item.href;
    if (item.type === "group") return activeGroup === item.id;
    return false;
  }

  // the group of the page on the screen opens by itself; it can still be closed
  const opened = useNavGroups();
  const isOpen = ({ group }: PrimarySection) => !group || (opened[group.id] ?? group.open);
  const here = primaryNav.find((s) => s.items.some(isItemActive))?.group?.id;
  React.useEffect(() => {
    if (here) showNavGroup(here);
  }, [here, base]);

  return (
    <TooltipProvider delayDuration={500} skipDelayDuration={0} disableHoverableContent>
      <nav className="h-full w-[13rem] shrink-0 overflow-y-auto border-r border-slate-200 bg-white py-[14px]">
        {primaryNav.map((section, si) => (
          <div key={section.label}>
            {section.divider && <div className="mx-[18px] my-[10px] h-px bg-slate-100" />}
            <SectionHead
              section={section}
              open={isOpen(section)}
              first={si === 0}
              here={!!section.group && section.group.id === here}
              controls={`${idPrefix}-${si}`}
              onToggle={() => {
                if (!section.group) return;
                setSlide(true);
                setNavGroup(section.group.id, !isOpen(section));
              }}
            />

            <SectionItems id={`${idPrefix}-${si}`} group={!!section.group} open={isOpen(section)} slide={slide}>
              {section.items.map((item) => {
                const active = isItemActive(item);

                if (item.type === "cert") {
                  return (
                    <Link
                      key={item.label}
                      href={item.href}
                      onClick={onNavigate}
                      className={cn(
                        "mx-2 my-1 flex items-center gap-2.5 rounded-[7px] border px-3 py-2.5 text-[13px] font-semibold transition-colors",
                        active
                          ? "border-blue-md bg-blue-lt font-bold text-blue"
                          : "border-transparent text-slate-700 hover:border-blue-md hover:bg-blue-lt hover:text-blue",
                      )}
                    >
                      <ShieldCheck className="size-4.5 shrink-0" />
                      <span>{item.label}</span>
                      <span
                        className={cn(
                          "ml-auto rounded-full px-1.5 py-px text-[9px] font-bold tracking-[.02em]",
                          active ? "bg-white text-blue" : "bg-blue-lt text-blue",
                        )}
                      >
                        {item.badge}
                      </span>
                    </Link>
                  );
                }

                if (item.type === "locked") {
                  return (
                    <div
                      key={item.label}
                      aria-disabled
                      title="개발 예정입니다."
                      className="relative flex cursor-not-allowed items-center px-[18px] py-2 text-[13px] font-medium text-slate-600 opacity-40"
                    >
                      {item.label}
                      {item.badge && (
                        <span className="ml-auto rounded-full bg-purple-lt px-[7px] py-[1.5px] text-[9px] font-bold text-purple">
                          {item.badge}
                        </span>
                      )}
                    </div>
                  );
                }

                const href = item.type === "link" ? item.href : item.basePath;

                return (
                  <MenuTip key={item.label} text={item.tip}>
                    <Link
                      href={href}
                      onClick={onNavigate}
                      className={cn(
                        "relative flex items-center py-2 pr-[18px] text-[13px] font-medium text-slate-600 transition-colors",
                        section.group ? "pl-3" : "pl-[18px]",
                        "hover:bg-slate-50 hover:text-slate-800",
                        active &&
                          "bg-blue-lt font-bold text-blue before:absolute before:inset-y-0 before:w-[3px] before:bg-blue before:content-['']",
                        active && (section.group ? "before:-left-px" : "before:left-0"),
                      )}
                    >
                      {item.label}
                      {item.tip && <span aria-hidden className="ml-1.5 size-[5px] shrink-0 rounded-full bg-slate-300" />}
                      {item.type === "group" && (
                        <ChevronRight
                          className={cn(
                            "ml-auto size-[13px] shrink-0",
                            active ? "text-blue" : "text-slate-300",
                          )}
                        />
                      )}
                    </Link>
                  </MenuTip>
                );
              })}
            </SectionItems>
          </div>
        ))}
      </nav>
    </TooltipProvider>
  );
}
