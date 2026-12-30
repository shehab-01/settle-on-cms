"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";

import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { activeGroupFromPath } from "@/config/navigation";
import { splitTenantPath } from "@/lib/tenant-path";
import { getMe } from "@/lib/api/auth";
import { useAuthStore } from "@/stores/auth-store";
import { useYearStore } from "@/stores/year-store";
import { AppHeader } from "./app-header";
import { DemoBanner } from "./demo-banner";
import { YearBanner } from "./year-select";
import { PrimarySidebar } from "./primary-sidebar";
import { SecondarySidebar } from "./secondary-sidebar";
import { QuickActionFab } from "./quick-action-fab";
import {
  OnboardingDialog,
  shouldAutoShowOnboarding,
} from "./onboarding-dialog";
import { StudentProfileDrawer } from "@/components/student/student-profile-drawer";
import { RiskScoreModal } from "@/components/student/risk-score-modal";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  // Compare active-state against the un-prefixed base so /gangseo/dashboard/…
  // highlights the same nav items as /dashboard/… would.
  const { slug: urlSlug, base } = splitTenantPath(pathname);
  const activeGroup = activeGroupFromPath(base);
  const [mobileNavOpen, setMobileNavOpen] = React.useState(false);
  const [onboardingOpen, setOnboardingOpen] = React.useState(false);
  const [realSlug, setRealSlug] = React.useState<string | null>(null);

  // Hydrate the signed-in user; route operators to /admin. 401 (no/expired
  // session) → /login, coming back here afterwards.
  React.useEffect(() => {
    getMe()
      .then((me) => {
        if (me.role === "super_admin") {
          router.replace("/admin");
          return;
        }
        useAuthStore.getState().hydrate(
          {
            id: me.id,
            name: me.name ?? me.email,
            email: me.email,
            role: me.role,
          },
          me.tenant_name,
        );
        setRealSlug(me.tenant_slug);
        useYearStore.getState().load().catch(() => undefined); // without it the pages just have no selector
      })
      .catch(() => {
        const next = window.location.pathname + window.location.search;
        router.replace(`/login?next=${encodeURIComponent(next)}`);
      });
  }, [router]);

  // Slug honesty (UX, not security): the backend scopes data by the session, so a
  // wrong/missing URL slug can't leak data — it just shows a misleading URL. Once
  // we know the real slug, correct the address bar to /{realSlug}/… .
  React.useEffect(() => {
    if (!realSlug) return;
    if (urlSlug !== realSlug) {
      router.replace(`/${realSlug}${base}${window.location.search}`);
    }
  }, [realSlug, urlSlug, base, router]);

  // auto-show onboarding on first visit (per browser)
  React.useEffect(() => {
    if (shouldAutoShowOnboarding()) {
      const t = setTimeout(() => setOnboardingOpen(true), 600);
      return () => clearTimeout(t);
    }
  }, []);

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <AppHeader
        onOpenMobileNav={() => setMobileNavOpen(true)}
        onOpenHelp={() => setOnboardingOpen(true)}
      />
      <DemoBanner />
      <YearBanner />

      <div className="flex flex-1 overflow-hidden">
        {/* desktop rails */}
        <div className="hidden md:block">
          <PrimarySidebar />
        </div>
        {activeGroup && (
          <div className="hidden md:block">
            <SecondarySidebar group={activeGroup} />
          </div>
        )}

        {/* main content — fades in on each navigation */}
        <main className="flex-1 overflow-y-auto bg-background">
          <div
            key={pathname}
            // pb-24: at the end of a page the last buttons clear the round 빠른 작업 button (QuickActionFab)
            className="animate-in fade-in-0 slide-in-from-bottom-1 px-4 pb-24 pt-6 duration-150 md:px-7"
          >
            {children}
          </div>
        </main>
      </div>

      {/* mobile nav */}
      <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent side="left" className="w-[300px] gap-0 p-0">
          <SheetTitle className="sr-only">메뉴</SheetTitle>
          <div className="flex h-full">
            <PrimarySidebar idPrefix="nav-sheet" onNavigate={() => setMobileNavOpen(false)} />
            {activeGroup && (
              <SecondarySidebar
                group={activeGroup}
                variant="sheet"
                onNavigate={() => setMobileNavOpen(false)}
              />
            )}
          </div>
        </SheetContent>
      </Sheet>

      {/* global overlays — openable from anywhere */}
      <StudentProfileDrawer />
      <RiskScoreModal />
      <QuickActionFab />
      <OnboardingDialog open={onboardingOpen} onOpenChange={setOnboardingOpen} />
    </div>
  );
}
