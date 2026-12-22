# Decisions — WO v2.3 (degree programs, 3 tracks)

Work order: "SettleOn 개발자 작업지시서 (학위과정 3트랙 정량지표) v2.3" (2026-12-20) with wireframe v1 and the mapping
workbook (부록 A). The work order is a change order against this CMS (its §7 "현재 관찰" describes this app's screens).

Source of truth order: user decisions below > mapping workbook
(`backend/tests/fixtures/SettleOn_B안_매핑표_학위과정3트랙_v1.1.26.12.20.xlsx`) > work order v2.3 > wireframe v1.
Calculations follow the formulas in the NRF 02 workbooks (`backend/ieqas/forms/templates/`).

Decisions 1–36 were made while building the engine as a separate project (settleon-NRF) and carry over unchanged
unless marked. The engine itself was ported into `backend/ieqas/` (see its README).

## Merging into the CMS (2026-12-21)

| # | Topic | Decision |
|---|---|---|
| 37 | Where v2.3 goes | Into this CMS, not a separate app (CEO, 2026-12-21). The CMS keeps its login, roles, slug URLs, operator console, visa/counseling/student features and the 7-step upload UI with header mapping. The calculation core comes from settleon-NRF unchanged, behind adapters. |
| 38 | Readiness score | The /100 score and the five /20 bars are removed (user; WO §7 지표 종합: "점수 표시는 충족/미충족과 여유폭으로 대체"). This retires the July rubric (`api/services/home.py`). |
| 39 | Upload semantics | Confirming an official form (1)(2)(4)–(9) replaces that form's data for the school (user). Form (3) 체류만료일·비자 is outside the 02 forms and "변경 없음" in the mapping workbook, so it keeps its current merge behaviour. |
| 40 | Existing data (WO-15) | cms.settle-on.com holds no real university data yet (user), so WO-15 is limited to schema compatibility: rows uploaded before v2.3 must still load. Supersedes the data part of #33. |
| 41 | LibreOffice on the server | To be installed in the backend image with the 공시 import (not yet done): WO §6 says 대학알리미 xlsx is converted to csv with LibreOffice on the server. Also used by the parity tests. |
| 42 | Old monitoring pages | Kept as internal tools (the WO does not remove them). They read thresholds from the rule engine instead of hard-coded tables (WO §1: "기준값은 코드에 쓰지 않는다"), and illegal-stay screens say "내부 관리용, 법무부 산정값과 다름" (mapping workbook, 업로드양식개정안 (5)). |
| 43 | Login | #34–36 are superseded by the CMS's own auth (argon2, emailed invites, roles super_admin / admin / international_office_member, one school per account). NRF's `admin` maps to the CMS operator (super_admin). |

## CMS data model (Phase 1, 2026-12-21)

| # | Topic | Decision |
|---|---|---|
| 44 | Additive transition | Migrations 0027–0029 only add: new columns are nullable or defaulted, new codes widen CHECKs, nothing is dropped, and every step downgrades (v2.3-only codes map back to the nearest old one). Unique keys that the replace-on-confirm uploads need (one row per test, per tuition semester) change with the code that writes them (Phase 3); old columns (`certification_status`, `region`, `topik_scores`, `indicator_thresholds`) are dropped once nothing reads them. The app runs unchanged at every commit. |
| 45 | Vocabulary | CMS categorical columns keep their English codes (`ENROLLED`, `4YEAR`, `KO_ARTS`, ...); `api/services/ieqas_vocab.py` is the only place that translates to the core's values (`재학`, `univ4`, `한국어 예체능`), and a test keeps it equal to both the core enums and the DB CHECKs. Text the rules compare as-is (납부방법, 장학금 유형, 인정유형) is stored as the form's Korean text. `rule_configs`, `exemption_records` and `disclosure_*` use the core's vocabulary directly (`lang_new`, `univ4`, `'*'`), because only the core reads them. |
| 46 | course_type | `tenants.course_type` and a `course_type` column (default `degree`) on every new v2.3 table, as in NRF; the old per-student tables do not get one until a second course type exists (WO: 학위과정 only, 어학연수 later). |
| 47 | Existing tables reused | Forms reuse the CMS tables where the shape fits: (6) `tuition_records`, (7) `law_education_completions`, (9) `law_education_sessions` (`session_no` = 프로그램ID, `topic` = 주요내용, new `name`, `minutes`), (4) `attendance_records` (+ 평균학점), (5) `illegal_stay_confirmations` (+ 담당자). Form (2) gets `language_scores` (one row per test, 11 families) in place of `topik_scores` (one proof per student, unique on 학번), which stays for the old pages until Phase 4. |
| 48 | Results | `indicator_results.stage` NULL = the old yearly result and imported past years; `before` / `after` = v2.3 소명 전/후. The unique key includes stage (NULLS NOT DISTINCT), so both kinds coexist; the old readers filter `stage IS NULL`. Core indicators map to `indicators.code` + `applicant_type` (lang_new = LANGUAGE/NEW, lang_enrolled = LANGUAGE/ENROLLED; VIDEO30 added). The track verdict is one `verdict_results` row per school and evaluation year. |
| 49 | Form cell map | Stays in `ieqas/rules/seed/form_cell_map_2026.yaml`, no table: it describes the official template files, which ship with the code, and changes only with them. |
| 50 | Settings backfill | `track` = `survey` for NOT_CERTIFIED schools, else `monitoring` (a 신규인증 school is set by hand). `enrolled_foreign_count` starts as `enrollment_count`. `sido` starts empty; until it is set, 수도권 falls back to the old `region` = METRO (`ieqas_vocab.is_capital`). |
| 51 | Evidence table name | 소명 증빙 files are `claim_evidence_files`; NRF's `evidence_files` name would collide in meaning with the CMS's `evidence_items` (증빙자료 관리대장 checklist), which is a different feature and stays. |

## Recalculation in the CMS (Phase 2, 2026-12-21)

| # | Topic | Decision |
|---|---|---|
| 52 | Where the code sits | The pure half of NRF's recalc service is `ieqas/pipeline.py` (`TenantData`, `calculate`, JSON helpers). `api/services/ieqas_recalc.py` loads the CMS rows into `TenantData`, builds the `CalcContext` from the school's settings and stores the results. Rules are the national rows for the school's 평가연도 and course plus its own overrides; only 2026 is seeded, so another year reports "no rule" instead of guessing. |
| 53 | Rows stored before v2.3 (WO-15) | Loaded as they are, nothing inferred: a 등록금 row without 고지액 is excluded with the reason "고지액 누락" (납입액 is not 고지액); `admission_ym` is not turned into 입학학기, so without 입학구분/입학학기 nobody counts as 신입 (as NRF #33); rows without a form row number are numbered in stored order. Form (9) sessions: name falls back to 주제, minutes to 교육시간 × 60, and a session without a date is left out (it cannot be placed in the 교육기간). Only confirmed 불법체류 rows count. `topik_scores` is not read by v2.3: form (2) writes `language_scores` from Phase 3. An empty 계열 is filled from the 학과 → 계열 map at calculation time. |
| 54 | When it runs | After every upload confirm (any form: the roster feeds every indicator), settings save, student-record edit and POST /admin/recalc-all, after the old recalc and in its own savepoint. A v2.3 failure is logged and returned as `"ieqas": {"ok": false, "error": …}`; it never undoes the upload or edit. Each run replaces the school's stage rows and verdict for that year. |
| 55 | Results API | `GET /ieqas/verdict`, `POST /ieqas/recalculate`, `GET /ieqas/indicators` (stored before/after per indicator), `GET /ieqas/indicators/{key}` (row-level reasons, computed on demand), in NRF's response shape so its screens port directly (Phase 4). A school with no stored verdict is calculated on first read. |
| 56 | `passed` on v2.3 rows | Set from the judgment (충족·부실 아님 = true, 미충족·부실 = false, none = null), so a reader that only knows `passed` reads a stage row correctly. |

## User decisions (2026-12-21)

1. **자체평가 cap applies only to 신입 code ⑤** (국내대학 부설 어학연수기관 1년 이상). 재학 ⑤ is 국내학교 졸업 and has
   no cap. The ⑤ count is capped at 10% of the denominator for 신규·모니터링 and 5% for 실태조사. The values are
   unconfirmed (U-11) and live in `rule_configs` (`LANG_CAP`).
2. **Student fields**
   - `program_level`: 학부, 전문학사, 석사, 박사, 석박사통합, 전문기술석사
   - `admission_kind`: 신입, 편입, 재입학
   - `entry_track`: 한국어 비예체능, 한국어 예체능, 영어트랙
   - 대학원대학 is a school type, not a program level.
3. **Money and rounding**: sum in won, truncate each total to 천원, then apply the template formula, e.g.
   `=ROUND(((C15-D15)/B15)/((F15-G15)/E15)*100,2)`. Use `Decimal` with `ROUND_HALF_UP`; never Python `round()`.
4. **Verdict**: 모니터링 and 실태조사 get a full verdict. 신규 shows "판정 보류" with each area's quantitative status
   until qualitative inputs exist.
5. **Every threshold lives in `rule_configs`**, keyed by indicator, track, school type, course type and year.

## Defaults approved with the plan (2026-12-21)

| # | Topic | Decision |
|---|---|---|
| 1 | Wireframe screens 2–4 cap 재학 ⑤ | Ignored. Only the 신입 ⑤ count is capped; no cap panel on 재학 screens. |
| 2 | Cap rounding | Cap = floor(cap% × (⑨+⑩)) whole students. When over the cap, keep ⑤ students in student-number order. |
| 3 | 4-바-1 comparison | Compare only 재학 (소명 전) and 중도탈락 with 공시. 신입 has no 공시 source. |
| 4 | 단순동영상 Y/N (WO-12) | Minimal Y/N + 규정 text input moved into P0 for the 실태조사 verdict. |
| 5 | 불법체류율 (기본요건) | School enters the 법무부 count if known; otherwise estimated from form (5). Verdict labelled "참고용 추정". |
| 6 | English-track thresholds | Added CBT 197, IELTS 5.5, CEFR B2, TEPS 600 from all three 01 reports. NEW TEPS defaults to 326 (form) with the U-01 warning; school may switch to 202. |
| 7 | 영어권 students | Per-student Y/N flag (stored on the student; uploaded in form (1)). |
| 8 | 전문기술석사 at 전문대 | Excluded from tuition, law education and language. |
| 9 | Former students | Form (1) covers everyone enrolled since 2025-03-01, with a 학적변동일 column. |
| 10 | 신입 definition | 신입 + 편입 admitted in 2025-2 or 2026-1; 재입학 excluded. |
| 11 | Student meeting TOPIK and English | Counted once. 영어트랙: English column first, then TOPIK. 한국어 tracks: TOPIK only. |
| 12 | Tuition denominator zero | "산출 불가", counted as not met (모니터링/실태조사). 신규 univ4 with graduate students only: indicator excluded (mapping `TUITION.제외.대학원만`). |
| 13 | Form (10) units | Won per semester, summed, then truncated to 천원 like the foreign values. |

## Defaults chosen during the build (2026-12-21)

| # | Topic | Decision |
|---|---|---|
| 14 | Missing uploads | An indicator whose form was never uploaded is "입력 필요" (no judgment), not "미충족". The verdict is "incomplete" only when the missing input could still change the outcome. A form that is uploaded but leaves nobody in the population is "산출 불가" and counts as not met / 부실. |
| 15 | Scholarship types | Form (6) uses 교내/교외/생활비성. 교내 (and its sub-types 성적우수, 저소득층, 근로, …) is accepted; 교외 and 생활비성 are excluded (`TUITION_SCHOLARSHIP_ACCEPTED`, form A-3 M45). |
| 16 | 재학 소명 code ② | A 신입 student claimed with ② is removed from the 소명 후 denominator (`LANG_ENR_EXCLUDE_NEW_CODE`). |
| 17 | 영어권 (재학) | The 영어권 flag counts in the 영어권 column only for 영어트랙 students; for 한국어 tracks it needs a 소명 code. |
| 18 | TOEFL iBT scale | From 2026-01-21 iBT is scored 1–6. A score above 6 dated on or after that day is not counted and is flagged "척도 확인 필요" (`LANG_EN_SCALE_MAX`). |
| 19 | Basis dates | Inclusive: a student admitted on the basis date counts, and a 학적 change dated on the basis date already applies. Only the latest 학적 change is stored, so a student with two changes after the basis date needs a manual check. |
| 20 | 불법체류 estimate | Distinct students in form (5) with a 확인일 in (basis − 12 months, basis]. Before and after 소명 are the same. |
| 21 | 중도탈락 tier | The tier uses 4-바-2 총계(A) from settings; when it is empty, the 재적 count is used with a warning. |
| 22 | 공시 import | Only the latest file per 학교 구분 (대학, 전문대학, 대학원, 대학원대학) counts. The school's row is found by normalized name or a `SchoolNameMap` alias, and each file goes to the 학위과정 or 대학원 column for the school type. A later manual entry replaces imported values. |

## WO-08 소명 defaults (2026-12-21, to confirm)

| # | Topic | Decision |
|---|---|---|
| 23 | 소명 without evidence | Still counted in 소명 후 and flagged "증빙 필요" (pending), for language, 중도탈락, 등록금 and 법령교육 소명. With `CLAIM_EVIDENCE_REQUIRED` = Y only 소명 with evidence count. Evidence is an attached file or the 증빙 ID column of the upload. |
| 24 | Screen vs upload | The 소명 screen and the form (2)/(8) uploads write the same 소명 set; the last save wins. The upload preview warns when 소명 entered on the screen will be replaced. Evidence files are keyed by (indicator, 학번), so they survive a replaced set. |
| 25 | 중도탈락 소명 | Each counted C-1 소명자 (code 1/2/3) comes off the 공시 중도탈락 count; 재적 stays the 공시 value. A student in form (5) (불법체류) comes off only with code 1 (`DROPOUT_CLAIM_ILLEGAL_CODES`). A roster student who did not leave (자퇴·제적) in 2025-03-01..2026-02-28 is not counted; a student missing from the roster counts with a warning. C-1 values typed on the 공시 대조 page win over the list, with a warning when they differ. |
| 26 | 재학 소명 ① | Checked against data: TOPIK II points ≥ 90% of the required 급's cut score (`TOPIK_LEVEL_SCORE`: 3급 120, 4급 150, 5급 190, 6급 230), 출석 ≥ 90% and 평균학점 ≥ C (2.0, or a letter) from form (4) (`LANG_ENR_CLAIM1`). Data present and failing: not counted. Data missing: counted with "요건 확인 불가 … 증빙으로 확인 필요". Students meeting ① without a 소명 are listed as candidates. |
| 27 | Evidence files | Stored in Postgres (bytea), up to 20 MB, extensions pdf, jpg, jpeg, png, gif, hwp, hwpx, doc, docx, xls, xlsx, zip. Downloads check the tenant. |
| 28 | New forms | (4) 출석률·평균학점 (학번, 출석률 %, 평균학점 as 0–4.5 or a letter, 기준 학기) and (8) 중도탈락 소명자 (the C-1 columns: 연도/학기, 소명내용 1–3, 기타사유, 증빙 ID). |
| 29 | TOPIK points | A TOPIK score without a 급 that is above 6 is read as TOPIK II points and converted to a 급 with `TOPIK_LEVEL_SCORE` (it used to be read as 급 140). |

## WO-10, 13, 14, 15 (2026-12-21, to confirm)

| # | Topic | Decision |
|---|---|---|
| 30 | 서식 검증 (WO-10) | The school uploads its own filled 02 workbook on `/form-check`. SettleOn compares 집계값, 대학 검토 값, 재단 양식 값 (the formula result Excel cached) and TRUE 여부 per indicator and stage. Blank and 0 are equal for counts and money. 법령교육 programs are matched by name. A file without cached results is flagged "계산값 없음". The file is read in memory and never stored. |
| 31 | 데이터 초기화 (WO-13) | Re-authentication is the logged-in user's own password plus typing the school name. Five wrong passwords in 15 minutes lock reset. Before deleting, a gzip'd JSON copy of every deleted row (evidence files included, base64) is stored in `data_backups` and can be downloaded. Settings, the 학과 → 계열 map, the audit log and backups stay. |
| 32 | 감사 로그 (WO-14) | `audit_logs` records 소명 (one row per student), evidence, settings (changed fields only), 내국인 집계, 공시값 and reasons, 공시 file imports, 학과 → 계열, upload confirms, resets and refused reset passwords. Rows are only added; there is no edit or delete route. `actor` is the logged-in account's email; account changes for a school (created, moved, reset) appear in that school's log. |
| 33 | 이전 데이터 (WO-15) | This codebase started empty, so there is no earlier SettleOn database to migrate. The v2.3 student fields are nullable and rows without them load and recalculate on every screen (tested). Migrating the old SettleOn's data needs its schema (U-14). |

## Login (2026-12-21) — superseded by #43

| # | Topic | Decision |
|---|---|---|
| 34 | Login | Email + password for now (user's choice), to be replaced by the existing SettleOn's login when the CEO decides. Passwords are hashed with scrypt (Python standard library). A random session token sits in an httpOnly, SameSite=Lax cookie; only its SHA-256 is stored (`auth_sessions`), so logout, password change, reset and deactivation end sessions at once. To swap the mechanism, change how `current_user` in `app/api/deps.py` (settleon-NRF) finds the user; `users` keeps role and school. |
| 35 | Who sees what | Roles `school` (own school only, no school picker; another school's id gets 403) and `admin` (every school, 계정 관리, adds schools, edits the shared school-name aliases). |
| 36 | Accounts | No sign-up. Admins create accounts (`/admin/users`, or `python -m app.tools.create_user` (settleon-NRF) for the first admin). New and reset accounts get a 12-character temporary password shown once; it must be changed before any data is shown. Passwords: 10+ characters, not the email. Five failed logins lock the account for 15 minutes. Admins cannot deactivate or demote themselves. |

## Open items (not blocking)

- TC-01..TC-11 are cited in the WO but not defined anywhere; SettleOn's own tests carry those ids.
- WO says 11 P0 tasks; its table lists 10 (WO-01..07, 09, 11, 16).
- WO-09 parser has no sample 대학알리미 files and no 17-campus name list; it is tested with synthetic files only.
  4-바-2 총계(A) (dropout tier, U-05) is a settings field.
- WO-16 needs a pilot school's data. Run its uploads, then `template_check --tenant <id> --school-file <their 02>` or
  the 서식 검증 screen.
- Login is email + password (#34). No email sending yet, so there is no "forgot password" link; an admin resets it.
- 등록금 and 법령교육 소명 are marked in forms (6)/(7) (비고 '소명'); the 소명 screen shows them read-only and takes their evidence.
- 재학 enrolled = status 재학 on the basis date (휴학 excluded). 4-바-1 재적 scope is unconfirmed (U-16); a
  mismatch with 공시 raises a warning.
