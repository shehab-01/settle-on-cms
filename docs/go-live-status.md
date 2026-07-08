# SettleOn Phase 1-A — Go-Live Status

Living checklist of every dashboard URL and whether it shows **real backend data**
(live) or still **mock/static**. Scope: make every page live EXCEPT the locked
(`잠김`) and planned (`예정`) items. SMS/email/Google-auth are deferred to the end.

Legend: ✅ live · 🟡 partial · ⬜ to do · ⛔ out of scope

Runbook for the clean-DB calculation check: `backend/docs/calc-check.md`.

---

## Status at a glance (2026-07-08)

Code-traced inventory of all **46** dashboard pages: **35 LIVE · 2 PARTIAL · 8 MOCK · 1 DISABLED**.

**All in-scope pages are live.** The only genuinely-remaining engineering is:
- **SMS/email** — the 6 non-visa `*/alert` pages, `/illegal-stay/report`, and
  `/operations/alertlog` are built but their send/log is stubbed (deferred to the end).
- **Historical snapshots** — the two PARTIAL pages (home, nationality) keep static
  추이/연도별 trend charts because we don't store `indicator_results` across years yet.

Everything a university actually views and edits day-to-day runs on real data.

---

## ✅ Live (reads real DB)

| URL | Screen | Endpoint |
|---|---|---|
| `/dashboard/upload` | 엑셀 업로드 | `/uploads/{t}/validate·commit`, `/uploads/history` |
| `/dashboard/settings` | 대학 기준 설정 | `GET·PUT /tenant/config` |
| `/dashboard/indicators` | 5개 지표 종합 | `/indicators/summary` |
| `/dashboard/illegal-stay/risk` | 위험군 명단 | `/illegal-stay/risk` |
| `/dashboard/dropout/list` | 탈락 학생 명단 | `/dropout/list` |
| `/dashboard/dropout/risk` | 위험 예측 명단 | `/dropout/risk` |
| `/dashboard/tuition/list` | 명단 조회 | `/tuition/list` |
| `/dashboard/law-education/list` | 명단 조회 | `/law-education/list` |
| `/dashboard/language/list` | 명단 조회 | `/language/list` |
| `/dashboard/nationality/list` | 명단 조회 | `/nation/list` |
| `/dashboard/visa` | 비자 대시보드 | `/visa/summary`, `/visa/flow` (전환흐름 chart now live) |
| `/dashboard/visa/list` | 명단 조회 | `/visa/list` |
| `/dashboard/visa/expire` | 만료 임박 | `/visa/expire` |
| `/dashboard/visa/change` | 비자 변경 예정 | `/visa/changes` (GET/POST/PATCH/DELETE) |
| `/dashboard/visa/extension` | 체류연장 신청현황 | `/visa/extension`, PATCH `/visa/student/{no}` |
| `/dashboard/visa/appointment` | 출입국 예약현황 | `/visa/appointments`, PATCH `/visa/student/{no}` |
| `/dashboard/visa/alert` | 만료임박 알림 | 대상 buckets from `/visa/expire` (send stubbed) |
| `/dashboard/history` | 연도별 결과 | `/indicators/history/years` |
| `/dashboard/history/docs` | 제출자료 | `/evidence` |
| `/dashboard/history/request` | 보완요청 | `/history/requests` (GET/POST) |
| `/dashboard/history/action` | 조치내역 | `/history/actions` (GET/POST) |
| `/dashboard/nationality` | 분포 대시보드 | `/nation/summary` (연도추이 chart static → PARTIAL) |
| `/dashboard/nationality/list` | 명단 조회 | `/nation/list` |
| `/dashboard/nationality/analysis` | 심층 분석 | `/nation/analysis` |
| `/dashboard/operations` | 증빙자료 관리대장 | `/evidence` (GET/PATCH) |
| `/dashboard/operations/counsel` | 상담 이력 | `/operations/counsel` (GET/POST), `/students/list` |
| `/dashboard/operations/complaint` | 민원 이력 | `/operations/complaints` (GET/POST) |
| `/dashboard/operations/audit` | 감사로그 | `/operations/audit` |
| `/dashboard/users` | 사용자 관리 | `/users` (GET/POST), PATCH verify·role·status |
| `/dashboard/users/[id]` | 사용자 상세 | `/users/{id}` |
| `/dashboard/students` | 학생 명단 (+risk modal) | `/students/list`, `/students/{id}/risk` |
| `/dashboard/students/[id]` | 학생 상세/편집 | `/students/{id}/detail`, PUT/DELETE `/students/{id}/{domain}` |
| `/dashboard/illegal-stay` | 모니터링 현황 (KPIs+badge) | `/indicators/summary`, `/indicators/trends` |
| `/dashboard/illegal-stay/risk` | 위험군 명단 | `/illegal-stay/risk` |
| `/dashboard/dropout` | 추이 대시보드 (KPIs+badge) | `/indicators/summary`, `/indicators/trends` |
| `/dashboard/tuition` | 대시보드 (KPIs+badge) | `/indicators/summary` |
| `/dashboard/law-education` | 대시보드 (KPIs+badge) | `/indicators/summary` |
| `/dashboard/language` | 대시보드 (신입/재학 KPIs+badge) | `/indicators/summary`, `/indicators/trends` |

> Note: the KPI cards + status badge on the 5 indicator dashboards are live. Their
> **연도별/월별 추이 charts stay static** — trends need historical `indicator_results`
> across years, which we don't store yet.

**🟡 Partial (live data + static trend chart):**
- `/dashboard` — 홈: 위험학생 TOP5 (`/students/risk/top5`) + 비자/국적 charts
  (`/visa/summary`,`/nation/summary`) live; readiness/todo/timeline cards + dropout
  trend line static.
- `/dashboard/nationality` — 분포 meters live (`/nation/summary`); 연도 추이 line static.

---

## ⬜ To do

### A. Indicator dashboards — KPI cards + 추이 charts  ← DONE
- [x] `/dashboard/illegal-stay` — KPIs+badge live (TREND/COMPARE static)
- [x] `/dashboard/dropout` — KPIs+badge live (trend static)
- [x] `/dashboard/tuition` — KPIs+badge live (criteria table static)
- [x] `/dashboard/law-education` — KPIs+badge live
- [x] `/dashboard/language` — 신입/재학 KPIs+badge live (trend static)
- [x] `/dashboard` — 홈: 위험학생 TOP5 + 비자/국적 분포 charts live (`/students/risk/top5`).
      Demo-scenario switcher (readiness/status/todo counts) intentionally kept as showcase.
- [x] `/dashboard/visa` — 비자 대시보드 KPI counts live (`/visa/summary`); 전환흐름 chart now live too (`/visa/flow`, see §C)
- [x] `/dashboard/nationality` — 분포 대시보드 live (`/nation/summary`); 연도추이 chart static

### B. Student profile drawer (8-tab slide panel)  ← DONE
- [x] `/dashboard/students` → drawer — `/students/{id}` aggregates basic/visa/counsel/
      topik/law-edu tabs from the DB. 위험점수 추이 shows the current score only
      (no 6-month history), 제출서류 + 알림발송 이력 empty (no docs table / no alerts yet).

### C. Visa sub-pages  ← DONE (2026-07-07)
- [x] `/dashboard/visa/change` — 비자 변경 예정: live CRUD (`/visa/changes`) with a
      create-dialog, inline status Select, delete.
- [x] `/dashboard/visa/extension` — 체류연장 신청현황: live KPIs + rows (`/visa/extension`),
      inline status Select (`PATCH /visa/student/{no}`; 신청완료 auto-stamps apply_date).
- [x] `/dashboard/visa/appointment` — 출입국 예약현황: live (`/visa/appointments`) with a
      book/edit dialog (`PATCH /visa/student/{no}`).
- [x] `/dashboard/visa` — 전환흐름 chart now live (`/visa/flow`, aggregates change requests).
- [x] `/dashboard/visa/alert` — 대상 buckets now computed live from `/visa/expire` (send stubbed).
> Migration **0021**: `visa_change_requests` table + `visa_records` gained
> extension_apply_date/appointment_reason/appointment_org (extension_applied/status +
> appointment_at existed since 0003, never written). Per-student visa edit was already
> live via `PUT /students/{sno}/visa` + the student-detail dialog — extended with the
> workflow fields. demo_visa.py seeds the workflow data + 6 change requests.
> **Correction to the earlier note below**: these pages are UI-entered workflow (not in the
> CEO workbook), and are now live — they are no longer "dropped".

### D. Nationality analysis  ← DONE
- [x] `/dashboard/nationality/analysis` — 심층 분석: live (`/nation/analysis`).

### E. Operations center
- [x] `/dashboard/operations` — 증빙자료: live evidence 관리대장 (sheet 15) with status
      summary KPIs + editable 제출 상태 dropdown (`GET/PATCH /evidence`). Migration 0016,
      seed `seeds/evidence.py` (19 items).
- [ ] `/dashboard/operations/alertlog` — 알림발송 이력 (MOCK; log of alert sends, which don't happen yet — deferred w/ SMS/email)
- [x] `/dashboard/operations/counsel` — 상담 이력: live `GET /operations/counsel`
      + **staff create-in-UI** (`POST /operations/counsel`): "＋ 상담 등록" dialog
      searches the roster (reuses `/students/list`), picks a student, saves a
      counseling summary. Also demo-seeded via `seeds/counseling.py` as prior history.
- [x] `/dashboard/operations/complaint` — 민원 이력: live `GET/POST /operations/complaints`
- [~] `/dashboard/operations/notice` — 공지사항: **disabled** (nav item greyed "준비중",
      page shows a placeholder) — deferred by product decision, not building now.
- [x] `/dashboard/operations/audit` — 감사로그: live `GET /operations/audit`
      (audit_logs + users join; action→KR label, meta-derived 대상). Populated at
      runtime by 업로드(UPLOAD_COMMIT) + 재계산(RECALC_*) + 상담등록(COUNSEL_CREATE) +
      증빙상태변경(EVIDENCE_UPDATE); no seed needed — fills as you use the app.

### F. Certification history  ← DONE
- [x] `/dashboard/history` — 연도별 결과: live (`/indicators/history/years`)
- [x] `/dashboard/history/docs` — 제출자료: live from the same 증빙자료 관리대장
      (`GET /evidence`), read-only view
- [x] `/dashboard/history/request` — 보완요청: live (`/history/requests` GET/POST)
- [x] `/dashboard/history/action` — 조치내역: live (`/history/actions` GET/POST)

### G. Users (설정)
- [x] `/dashboard/users` — 사용자 관리: live, **tenant-scoped** (`GET /users`,
      `PATCH /users/{id}/verify·role·status`). Lists only the university's own
      users (대학 관리자 + 국제처 담당자); SaaS operator never appears here.
- [x] `/dashboard/users/[id]` — 사용자 상세: live (`GET /users/{id}`). 활동로그 from
      audit_logs by actor (empty until auth stamps an actor); 로그인이력 empty (no
      login tracking); phone "-" (no column). Seed: `seeds/users.py`.

### G2. SaaS-operator console (cross-tenant) — NEW
- [x] `/admin` — 대학(테넌트) 관리: list every tenant + user/student counts
      (`GET /admin/tenants`), onboard a tenant + its admin (`POST /admin/tenants` w/
      `admin_email`), drill into any tenant's users (`GET /admin/tenants/{id}/users`).
      Own layout (outside the dashboard chrome), gated by `AdminGuard` + real
      `require_operator` (active super_admin only).

### G3. Authentication (Google OAuth) — DONE ✅
- [x] Backend-driven Authorization-Code flow, **invite-only**, httpOnly access+refresh
      cookies (rotation + reuse-revoke). `/auth/google/login·callback·me·refresh·logout`.
- [x] `get_current_tenant_id` = signed-in user's tenant (403 for operators);
      `require_operator` = active super_admin. `POST /users` (admin invites office users).
- [x] Frontend: `/login`, `/pending`, `middleware.ts` cookie gate, `AdminGuard`, axios
      `withCredentials` + 401→refresh retry, auth-store hydrated from `/auth/me`; header
      shows user + university name + logout.
- [x] Audit trail now stamps `actor_user_id` (upload/recalc/counsel/evidence) → 감사로그
      shows the acting user, not just "시스템".
- Config: `backend/.env` (GOOGLE_*, JWT_SECRET, FRONTEND_URL); migration 0017.
- NOTE: SMS/email still deferred (all `*/alert` pages).

### H. Alert-send pages (depend on SMS/email — deferred to the end)
- [ ] `/dashboard/illegal-stay/alert`
- [ ] `/dashboard/illegal-stay/report` — 신고 처리
- [ ] `/dashboard/dropout/alert`
- [ ] `/dashboard/tuition/alert`
- [ ] `/dashboard/law-education/alert`
- [ ] `/dashboard/language/alert`
- [ ] `/dashboard/visa/alert`
- [ ] `/dashboard/nationality/alert`

---

## ⛔ Out of scope (locked / planned)
- 정성지표 5종 — 잠김 (Phase 1-B)
- 대학 API 연계 — 예정 (Phase 1-C)
- 보고서 양식 자동생성 — 예정 (Phase 1-C)

---

## Template alignment to CEO v3 IEQAS workbook (step by step)
The official workbook (SettleOn_IEQAS_양식_v3) is the spec of record. Aligning the
upload templates + calc logic to it, one step at a time:
- [x] **1. 불법체류 확정여부** — added `confirmed` (+`notified`); only 확정 counts in the
      numerator (recalc + risk + risk-roster all filter confirmed). Migration 0011.
- [x] **2. 등록금 등록여부** — added `registered`; 미납 students excluded from the
      tuition average (recalc filters registered). Migration 0012. Sample has a 미납
      row that would flip the verdict to FAIL if it weren't excluded.
- [x] **3. 공인언어 competency_type** — added `competency_type` + `recognized_level`;
      TOPIK/KIIP/세종/TOEFL/자체 all count (non-TOPIK alternatives qualify). recalc, 명단,
      risk-gap, profile all updated. UI relabeled "TOPIK 성적"→"공인언어능력" (dropdown +
      template + history label). Migration 0013. Sample proves KIIP 5단계 counts.
- [x] **4. 법령교육 운영현황/이수자 split** — new `law_education_sessions` table (차수·
      필수주제 포함여부); completions carry `session_no`; recalc counts only completions
      tied to a mandatory-topic session. **9th upload type "한국법령교육 운영현황"** added
      (pipeline generalized for non-student key via `spec.key`). Migration 0014.
- [x] **5. Student Master enrichment** — added 성명(영문)/국적코드(ISO)/학년/비고 to
      students; student-info template now also captures 담당교수/담당자 (existed in model,
      not on upload before). ym coercer tolerates bare year (입학연도). Migration 0015.
- [x] **Final pass**: regenerated `frontend/public/templates/*.xlsx` (9 files, header-only)
      to the official columns via `backend/scripts/make_templates.py`; added `law-session.xlsx`
      + the 9th download link in upload-area.tsx (TOPIK label → 공인언어능력). Alignment COMPLETE.
- Note: attendance is NOT in the official model (internal risk signal, never submitted).
- Not-yet-built pages the workbook defines: 15_증빙자료 관리대장 → Operations 증빙자료;
  99_제출 체크리스트 → History 제출자료.

## Non-URL backend follow-ups
- [ ] Date-window filtering: overstay past-12-months, dropout Mar 1–Feb 28.
- [ ] Language 3rd sub-indicator (졸업요건 정책) — currently only NEW + ENROLLED.
- [ ] Confirm the "3-of-4 core" certification rule against the 편람.
- [x] Fixed `frontend/src/components/common/charts.tsx` TS errors (Recharts Tooltip
      formatter typing). Frontend now `tsc --noEmit` clean — `next build` unblocked.
