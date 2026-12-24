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
| 53 | Rows stored before v2.3 (WO-15) | Loaded as they are, nothing inferred: a 등록금 row without 고지액 is excluded with the reason "고지액 누락" (납입액 is not 고지액; since #60 the reason reads "고지액 누락 (납부액만 있음: 고지액 필요)" when only 납부액 is stored); `admission_ym` is not turned into 입학학기, so without 입학구분/입학학기 nobody counts as 신입 (as NRF #33); rows without a form row number are numbered in stored order. Form (9) sessions: name falls back to 주제, minutes to 교육시간 × 60, and a session without a date is left out (it cannot be placed in the 교육기간). Only confirmed 불법체류 rows count. `topik_scores` is not read by v2.3: form (2) writes `language_scores` from Phase 3. An empty 계열 is filled from the 학과 → 계열 map at calculation time. |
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
| 23 | 소명 without evidence | Still counted in 소명 후 and flagged "증빙 필요" (pending), for language, 중도탈락, 등록금 and 법령교육 소명. With `CLAIM_EVIDENCE_REQUIRED` = Y only 소명 with evidence count. (Setting renamed: #132.) Evidence is an attached file or the 증빙 ID column of the upload. |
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

## Revision 2 of the WO (2026-12-22)

The CEO's final WO (`작업지시서 v2.3.docx`, "개정 2") adds WO-17~20, TC-17~21, U-17/U-18, the §7 screen table and
§9–10 (the 12-21 PDF stopped at §8). Wireframe v2 (12 screens) replaces v1. 매핑표 v1.2 adds an 입력 경로 column and
fields T-14~18, X-01~05; no rule changed, so the 2026 seed stands. The CEO was away: the user approved going ahead
with the defaults below, to be changed if the CEO disagrees.

| # | Topic | Decision |
|---|---|---|
| 57 | Screens edited in place | Existing CMS pages keep their menu entries and URLs; only the inside changes, to the form's three blocks (소명 전 / 소명 후 / 세부현황 명단) plus a "SettleOn 확인" box. "5개 지표 종합" (`/dashboard/indicators`) becomes "트랙별 종합 판정" with 신규 / 모니터링 / 실태조사 tabs: the school's own track opens, the other two are previews. 불법체류율 keeps its page, labelled 참고용, with thresholds from `rule_configs`. The /100 score and /20 bars go (#37). |
| 58 | New menu items | 소명 입력 and 공시 대조 have no CMS page, so both are added under 인증관리, as the wireframe's menu shows, ported from settleon-NRF `/claims` and `/disclosures`. Form (10) 내국인 집계, the 학과 → 계열 map and 서식 검증 (WO-10) go inside the settings and upload pages, not the menu. |
| 59 | Language 신입 / 재학 | Still one menu item; 신입 and 재학 are tabs on `/dashboard/language`. |
| 60 | 고지액 or 납부액 (U-18) | At upload the school says which one its tuition column holds. With 납부액 the rows load but 등록금 is 확정 불가 ("고지액 필요") until 고지액 is given; nothing is back-calculated. |
| 61 | 집계 대조 입력값 | The school's own ①~③ (and the 법령교육 table) are typed in the upload step, or filled from its 02 workbook when it uploads one. Differences are shown with a reason field. |
| 62 | Wide semester layout (U-17, X-02) | Built from WO §6: a row holds a From 학기 and a To 학기, each with 등록금, 납부일자, 장학금액, 입금일자. Each semester with data becomes one row; an empty one makes none. The real 호남대 header names are unknown, so the columns come through the column mapping; to be checked against 호남대's header row. |
| 63 | Saved column mappings (X-01) | The CMS's existing `upload_mapping_profiles` (per school, form and header fingerprint, applied automatically) carries over to the v2.3 forms; NRF had none. |

## Uploads and inputs (Phase 3, 2026-12-22)

| # | Topic | Decision |
|---|---|---|
| 64 | Form (8) | Holds 소명자 only (C-1), stored as `exemption_records` (indicator `dropout`, source `upload`). Uploads no longer write the old `dropout_records`; the 중도탈락 page reads form (1) 학적 from Phase 5. |
| 65 | Old indicator results | v2.3 uploads do not run the old per-indicator recalculation (`indicator_results` with stage NULL). Those rows go stale until Phase 5 replaces the old screens. The v2.3 result recalculates on every confirm. |
| 66 | Confirm replaces (WO-02) | Confirm replaces the form's data for the school. Form (1) is applied in place by 학번: students keep their ids, so CMS records (visa, counseling, …) stay. Students missing from the file are deleted with their records, and the preview gives the count first. Form (1) takes optional CMS columns (전공, 학년, 비자유형, 지도교수, 담당자, 이메일, 연락처, 비고) that overwrite only when the file has them. Forms (2) and (8) also replace 소명 rows typed on screen (the preview says how many); evidence files stay. Form (3) 체류만료일·비자 keeps the old merge upload. |
| 67 | Row checks and confirm | 학번 not in form (1): error for forms (2)(4)(5)(6)(7), whose tables reference students; warning for (8). 프로그램ID not in (9): error for (7). Text longer than its column: row error. Confirm is blocked while a row has an error, a required column is unmapped, or 집계 differences have no reason. 집계 입력값 are typed in the upload step for now; filling them from the 02 workbook comes with 서식 검증 (Phase 6). 오류 행 내려받기 gives the error rows as uploaded, with the messages. |
| 68 | T-14 휴학·자퇴 | A tuition row is excluded when the student's 학적 at the end of that semester (1학기 → 8.31, 2학기 → end of February) is 휴학, 자퇴 or 제적, from form (1) 학적 and 학적변동일. The old combined '휴학·자퇴·환불' column still reads, as before. 환불 is its own column. |
| 69 | T-15 복학자 | Excluded when 복학일 ≤ the semester end and 납부일 is before that semester's payment window. Window start = 3 months before the semester (2025-2: 2025-06-01, 2026-1: 2025-12-01), seeded as the 임시 rule `TUITION_PAY_WINDOW_START`, to confirm with 재단. |
| 70 | T-16~18 | A scholarship with 지급확정 N or 결산서 반영 N counts 0, with a warning. A blank one is 미입력 (#74, WO §6; this replaces the Phase 3 rule "blank counts"). Rows are listed by semester, then form row (T-17). A scholarship larger than 고지액 counts as entered, with a warning (T-18). |
| 71 | Keys | Form (6) is one row per (학번, 학기) and form (7) one per (학번, 프로그램ID) (migration 0030). Downgrading keeps each student's first row. |
| 72 | 학교명 별칭 | Used to find the school in 공시 files. The table is shared by all schools, so a school admin edits only the aliases that point to the school's own name. |
| 73 | Forms (10), (11), 학과 → 계열 | Available as API under `/ieqas/...` now; screens come in Phase 6. Any active user of the school can edit them, as with the school settings. Every change is audited and recalculates. 학과 → 계열 fills an empty 계열 at calculation time; students are not changed. |

## 미입력, review values and test cases (Phase 4, 2026-12-22)

| # | Topic | Decision |
|---|---|---|
| 74 | 미입력 (WO-18, WO §6) | These blanks make a row 미입력: 환불여부; 장학금 구분, 지급확정 or 결산서 반영 when the row has a scholarship; 고지액; 과정구분; 학적상태; and 학적변동일 when the status is not 재학. The row is kept. Its indicator shows 확정 불가: status `missing_input`, no judgment, the provisional value kept and marked 잠정, and the items listed. The upload marks such rows "미입력", which doesn't block confirming. |
| 75 | Only where it matters | A blank holds an indicator back only if filling it could change the result. 등록금: the row would otherwise be counted, or it is a 소명 row. 언어·법령: the student is not already known to be outside the population (for 신입, by 입학구분 or 입학학기; for 재학, by status on the basis date). Rows already out for another reason (e.g. paid after the basis date) don't hold anything back. 중도탈락 and 불법체류 are judged on 공시 and official values, so they never wait on form (1) blanks. |
| 76 | 복학일 | Taken from form (6) when given. Otherwise from form (1): a student now 재학 with a 학적변동일 counts as returned on that date. It is never 미입력 on its own. |
| 77 | Old combined column | If form (6) has only the old '휴학·자퇴·환불' column, N there means 환불여부 N, so older files don't turn 미입력. |
| 78 | Form (10) | 내국인 집계 for one semester but not the other is 미입력 for the missing semester. No form (10) at all keeps the "upload needed" message. |
| 79 | 법령교육 운영 | A program without 교육일자 is still left out of the calculation. A program attended by students in the population is 미입력 for 법령교육 if it has no 교육일자, or neither 교육시간 (분) nor 시간. |
| 80 | Verdict | An open (확정 불가) indicator makes the verdict 'incomplete' only when it could still change the outcome; the rule is unchanged. The label now reads "확정 불가: 미입력 항목이 남은 지표가 있습니다 (보완 입력 후 다시 계산)". |
| 81 | 보완 입력 (X-03) | `GET /ieqas/missing` lists the 미입력 items with the indicators each one holds back. `POST /ieqas/supplement` fills items from forms (1), (6) and (9). It uses the upload parsers, applies all or nothing, audits each change and recalculates. Form (10) keeps its own input (`PUT /ieqas/domestic`). Uploading the form again later replaces what was filled in (#66). |
| 82 | 대학 검토 값 (X-05, WO-20) | Stored per school, course, year, indicator and stage in `ieqas_review_values` (migration 0031) and typed on the indicator screen. Reading it from the school's 02 workbook comes with 서식 검증 (Phase 6). It has two decimals, like the form. TRUE 여부 = SettleOn's value rounded to two decimals (ROUND_HALF_UP) equals it. Every indicator takes one for each stage; the 중도탈락 screen shows 정보공시 (before) only. An empty value clears it. Changes are audited and don't recalculate, because the value is not an input. |
| 83 | Track tabs (X-04) | `GET /ieqas/verdict?track=new|monitoring|survey` returns the verdict and indicators for that track. A track other than the school's own is calculated on the fly and never stored. The school's track setting still decides what is stored. |
| 84 | TC-12 신규 | If a 신규 area can't reach 2/3 even with every open sub-indicator good, the verdict is 'fail_candidate' (불합격 후보 (예상)). Otherwise it stays '판정 보류'. Qualitative sub-indicators (Phase 1-B) stay open, so today only quantitative failures can trigger it (e.g. area C with 중도탈락 and 언어 both failing). |
| 85 | Test cases | The WO §9 cases TC-01~21 are tests named `test_tcNN_*`, listed in `docs/ieqas-test-cases.md`. NRF's own TC numbers are gone from test names. A guard test fails when a case has no test. |
| 86 | TC-13 일반 대학원 column | A school type without the 4-바-1 학위과정(대학원) column (대학원대학, 전문대학) cannot type values into it (422), as file import already refused. 공시 대조 leaves that column out, and an entered 신입 유학생 수 for it is ignored with a warning. |

## Screens edited in place (Phase 5, 2026-12-22)

| # | Topic | Decision |
|---|---|---|
| 87 | Indicator screens | 등록금, 언어 (신입·재학 tabs, `?tab=enrolled`), 법령, 중도탈락 and 불법체류 keep their routes and menu items. Each shows the form's 소명 전 / 소명 후 cells, 대학 검토 값 with TRUE 여부, the 세부현황 명단 (downloadable, form columns first, screen-only columns in blue) and SettleOn 확인. Scores and the v2.2 rule simulator are gone. |
| 88 | 명단 data | Indicator details now carry what the wireframe's 명단 need: student name, 국적, 학과, 계열, 과정, 입학학기, 입학구분 and 학적 (`students`); 법령교육 attendance rows saying which row counts and why not; 등록금 납부일 and 장학금 지급일; 언어 시험일 and 기타 소명사유; 중도탈락 기타사유; 프로그램 주제. |
| 89 | 트랙별 종합 판정 | Replaces "5개 지표 종합". Tabs for 신규 / 모니터링 / 실태조사; the school's own track is marked (신청) and the others are previews (#83). Qualitative sub-indicators show "잠김 (Phase 1-B)" and the report-only items "보고서에 작성". 단순동영상 30% 규정 (실태조사 핵심3) is entered on the 실태조사 tab. |
| 90 | 불법체류율 (참고용) | Shown as reference only (WO v2.3). The school can enter the official count (법무부 통보) and 재적 외국인학생 수 there; it replaces the estimate. The v2.2 simulator and its thresholds in the frontend were removed. |
| 91 | 중도탈락 적용 기준 | The screen shows only the band the rules applied (from the result), not a copy of the threshold table, so no threshold lives in the frontend. |
| 92 | 대학 기준 설정 (WO-01) | Track, 학교명, 학교유형, 시·도 (17; 수도권 decided by the server from the rules), 평가연도, 기준일 options, NEW TEPS basis, 법령교육 leavers option and the size fields. Saving writes a `TENANT_CONFIG_UPDATE` audit log with before and after of each changed field and recalculates. A null size clears it. The 대학원 신입 field is disabled and cleared for school types without that column (#86). |
| 93 | Track and 인증상태 | Saving the track also sets the old 인증상태: 모니터링 → 인증, others → 미인증, so v2.2 screens that still read it agree. |
| 94 | 국내학생 1인 평균 순등록금 | Deleted from settings (WO v2.3). Form (10) 내국인 집계 is typed on the settings page instead; an old stored average is shown once as "삭제된 항목" for reference and is not used. |
| 95 | 학과 → 계열 | Lives on the settings page. Its "미지정" list now holds only departments where some student has no 계열 in form (1); departments whose students already have one are not listed. |
| 96 | Home | The /100 인증 준비도 score and the /20 bars are replaced on both home screens by the track verdict, each indicator's 소명 후 value with 충족 / 미충족 and 여유폭, and KPI cards (재적 유학생, 핵심 지표 for the track, 소명 증빙 대기, 미입력). The demo presets no longer carry scores. |
| 97 | Menu | 인증관리 order follows the wireframe: 트랙별 종합 판정, 등록금부담률, 공인언어능력, 한국법령이수율, 중도탈락률, 불법체류율 (참고용), 인증이력. Each indicator's first sub-item is "지표 현황". 소명 입력 and 공시 대조 come in Phase 6. |
| 98 | 기준일 option text | The option labels on the screens are the 2026 wireframe dates written out; they don't follow 평가연도 yet. |

## 소명 입력, 공시 대조, 보완 입력 and 서식 검증 (Phase 6, 2026-12-22)

| # | Topic | Decision |
|---|---|---|
| 99 | 소명 입력 (WO-08) | Ported from NRF. It has one tab per indicator: 언어 신입 / 재학 and 중도탈락 take a code per 학번; 등록금 and 법령교육 take a 소명 mark on the form row. Each change is previewed (소명 전 / 소명 후, computed without saving). Saving replaces the indicator's set, audits only the students that changed (`IEQAS_CLAIMS_UPDATE`) and recalculates. A row from an upload that is left unchanged keeps source `upload` and its 증빙 ID. A 학번 that is not on the roster can be added; it is listed as 대상 아님. |
| 100 | 등록금 / 법령교육 소명 on screen | NRF showed these read-only; here the 소명 mark on the form (6) / (7) row can be set on screen. The key is (학번, 학기) or (학번, 프로그램ID). The screen lists rows the 소명 전 value leaves out, plus rows already marked; a 법령교육 student already counted through another program is not listed. Uploading the form again replaces the marks. |
| 101 | 소명 증빙 | Files are attached to (지표, 학번) and kept when the 소명 set is replaced. Accepted: pdf, jpg, jpeg, png, gif, hwp, hwpx, doc, docx, xls, xlsx and zip, up to 20 MB, stored in Postgres. Uploads and deletions are audited (file name, size and sha256, never the content) and recalculate, because 증빙 decides 소명 후 when 증빙 is required. |
| 102 | 공시 불일치 증빙 (WO-09) | Wireframe 09 asks for 사유 and 증빙. The 사유 stays in `disclosure_values.mismatch_reason`. The files go in a new `disclosure_evidence_files` table (migration 0032), keyed by (지표, base year), so they survive a re-imported 공시 file. They are audited and do not recalculate. `GET /ieqas/disclosures/compare` returns each indicator's files. |
| 103 | 서식 검증 (WO-10) | Ported from NRF `form_check`. The school's own 02 workbook is compared cell by cell. The file is never stored; each check is audited (`IEQAS_FORM_CHECK`). It uses the 평가연도's template; only 2026 templates exist, so other years are refused. |
| 104 | 대학 검토 값 from the workbook (X-05) | With "대학 검토 값을 이 파일의 값으로 저장", each numeric 대학 검토 값 cell is stored with source `workbook` and the usual `IEQAS_REVIEW_VALUE` audit. A blank cell keeps the stored value. A value with more than two decimals, or one that isn't a number, is not saved and is listed. Only 등록금, 법령, 언어 신입 and 언어 재학 have such a cell in the 02 forms, so 중도탈락 and 단순동영상 are never set this way. Nothing recalculates. |
| 105 | Menu | 인증관리: 소명 입력 and 공시 대조 after 불법체류율 (참고용), as in the wireframe sidebar. 데이터관리: 엑셀 업로드, 보완 입력, 서식 검증. The 확정 불가 notice on each indicator screen links to 보완 입력. |
| 106 | 공시 대조 screen (WO-09) | It imports 4-바-1 / 4-바-2 files (xlsx, csv). If the school name, year or 학교 구분 can't be matched, the options open so the user can retry. The 대조 결과 table carries an extra 충족률 row for 언어 재학. There is one 불일치 소명 card per mismatched indicator (사유 and 증빙); it also stays visible when a 사유 or file remains after the values match again. 공시값 can be typed in when there is no file, and the 학교명 별칭 can be managed there (school admin). |
| 107 | 보완 입력 screen (X-03) | The 미입력 items are grouped by 양식 1 / 6 / 9, with filter chips per indicator and a yellow input cell typed per field. A group can fill one value into all its empty cells. Only filled cells are sent. When the server refuses the batch (all or nothing), the cells it names turn red with their messages. Form (10) items link to 대학 기준 설정. |
| 108 | 불일치 사유 base year | The 사유 is saved on the 공시 row of the base year that 공시 대조 shows (from the rules). Before, it went on the latest stored base year, which could be a different row. |

## Data reset, audit and demo separation (Phase 7, 2026-12-22)

| # | Topic | Decision |
|---|---|---|
| 109 | Data reset (WO §7 위험 구역, WO-13) | `POST /admin/reset` now needs a school admin, the admin's password again (재인증) and the word 초기화. Before, it needed only `?confirm=yes` from any signed-in user, and it deleted the school's audit logs. The danger zone shows the rows it will delete before confirming. |
| 110 | What a reset deletes | Deleted: students and their rows, 법령교육 운영, 내국인 집계, 소명 and 증빙 files, 공시 values, imports and their 증빙, 대학 검토 값, upload history, and this 평가연도's results. Kept: 대학 기준 설정, users, rules and school overrides, 학과 → 계열, saved column mappings, 운영센터 records, earlier years' results (인증이력, e.g. imported history) and every audit log. After the reset the school is recalculated, so screens show 확정 불가 rather than old results. |
| 111 | Automatic backup | In the same transaction, before deleting, every row about to go is written to `tenant_backups` (migration 0033) as gzip JSON, with files as base64. The school admin can list and download the backups in the danger zone. Each download is audited, because the file holds students' personal data. Backups are kept until the school is deleted. There is no restore button; restoring is a manual task from the file. |
| 112 | Audit log screen (WO-14) | Every v2.3 action has a Korean label. Entries that store a summary show it as the target. A row opens to show 변경 전 / 변경 후 by field, from the stored meta. The screen states that logs are kept through a data reset. |
| 113 | WO-15 | Rows stored before v2.3 load and recalculate without the new fields (`test_rows_from_before_v23_still_calculate`). 인증이력 keeps reading the per-year rows (stage empty), so imported years still show. |
| 114 | Demo vs real (WO §7 홈, §10) | While a demo scenario is chosen on home, an amber banner on every dashboard page reads "예시 화면입니다. 숫자는 설명용이며 실제 데이터가 아닙니다", with a button back to 실데이터; a reload returns to 실데이터. The fixed counts on the 명단 pages (847, 249, 237) are removed, and the live total shows in the table footer. The 알림 발송 screens are not connected yet: they are marked 예시 화면 and their send buttons are disabled. |
| 115 | Home without the score | `/home/summary` now returns only `eval_year`, `todos` and `next_actions`; the v2.2 score, bars, status and `certified` are removed. The status row tiers come from the v2.3 verdict: pass / not_designated → 안정, on_hold / incomplete → 주의, fail_candidate → 경고, fail / designated → 위험. The header pill shows the track. Home components share one `/ieqas/verdict` request. |
| 116 | Labels (WO-13) | The tab title is "SettleOn CMS · 교육국제화 인증관리". The 등록금 명단 shows 고지액 (`billed_amount`), falling back to 납입액 for rows uploaded before v2.3. The student detail field that really is the paid amount is labelled 납부액. |

## Completion checks and the WO-16 tool (Phase 8, 2026-12-22)

| # | Topic | Decision |
|---|---|---|
| 117 | 서식 자동값 대조 (WO-16) | Ported from NRF's `template_check`. For each of the three tracks, SettleOn calculates the school's data as that track, fills the track's blank 02 template, LibreOffice recalculates it, and every 재단 양식 값 is compared with SettleOn's value to 2 decimal places; a TRUE 여부 cell must read TRUE. Rows where SettleOn has no input are listed as 입력 없음, not compared. It is on the 서식 검증 page (대조 실행, 채운 02 서식 내려받기), at `POST /ieqas/template-check` (audited) and in `scripts/ieqas_template_check.py <slug>` (exit code 1 on a difference). Nothing is stored. With the sample school all three tracks match. WO-16 passes when a pilot school's real data also shows 불일치 0 on all three tracks. LibreOffice runs now take turns in the backend process, because they share one profile folder. |
| 118 | Confirmed 미확정 values (WO §9) | A confirmed value takes effect by replacing its rule row; no code change. Tested with U-01: updating the one national row `LANG_EN_SCORE.*.*.NEW_TEPS.form_326` changes the next calculation. |
| 119 | Threshold literals (WO §9) | Search result: the calculation (`ieqas/calc`) has none (guard test). Elsewhere in `ieqas/` and the v2.3 services and routers, the numbers are HTTP codes, size limits, hours×60, claim code numbers, rule-priority weights and default years. |
| 120 | Upload size (WO §10 확인 항목) | The limit is 50,000 rows per file (`IEQAS_UPLOAD_ROW_LIMIT`), not 10,000. Timed in the server image with 1 GB of memory: 20,000 students (form 1) took 3 s to check and 8 s to save; 40,000 tuition rows (form 6, two semesters) took 8 s and 19 s; peak memory was 312 MB. Enough for the largest schools. |
| 121 | Server reset script | `scripts/reset_tenant.py` now resets the same way as the settings page: a backup first, audit logs kept, the reset audited, then a recalculation. Before, it deleted the audit logs. |
| 122 | Upload page order | The template list and the upload dropdown are in upload order: (1)–(6), (9), (7), (8). Going top to bottom then works: every form checks its 학번 against (1), and (7) still rejects a 프로그램ID not in (9) (#67). The form numbers are not changed. Choosing another form clears the chosen file. |
| 123 | Demo data | `backend/scripts/make_ieqas_demo.py OUT [--verify]` makes a fictional 4년제 university in Seoul with 100 degree students: the 9 upload files (named like the upload page), a guide with every value to type (settings, form 10, 공시), the 서식 검증 workbooks and a 보완 입력 file. Before 소명 only 등록금 passes; after 소명 3 of 4 do. `--verify` loads it into a rolled-back school and writes the results into the guide. Output goes to the gitignored `demo-files/`. |
| 124 | Home counts from v2.3 | The home cards and the bell no longer read the v2.2 summary. 법령교육 미이수 = the 법령 population minus the students who completed it (소명 후). 언어능력 미충족 (was "TOPIK 미충족") = students in the 신입 or 재학 population who neither meet the standard nor have a 소명, each counted once (a 신입 is in both). 위험학생 = every student with a risk signal (the TOP 5 list shows the highest), not the length of that list. 학생관리 shows the uploaded student count. The bell's language and 불법체류 alerts follow the 소명 후 judgments. |
| 125 | Results by year from v2.3 | The 추이 charts (home 중도탈락률 추이, 불법체류율 page) take a year's v2.3 소명 후 value when it has one, else its yearly row (stage NULL: imported past years and the v2.2 recalc the old visa upload still runs). 인증이력 shows a year with a stored track verdict from that verdict (track, 핵심 n/4 or 부실 n/5, the verdict label, each indicator's 소명 후 value); imported years keep the old summary. The 비자 summary counts 재적 students (재학·휴학) only, and the 비자 대시보드 cards group visa families (D-2-2 → D-2). On 한국법령이수율, a participation the rules leave out (under 60 min, no required topic, outside the window) is tagged 제외, not 오류; a program missing from (9) stays 오류. |
| 126 | 명단·알림 screens from v2.3; v2.2 recalc retired | The older sub-pages read the v2.3 calculation (`api/services/ieqas_lists.py`). 중도탈락 명단 = the students the roster recount counts as dropped (자퇴·제적 in the window), with their C-1 소명 (인정 / 미인정 · code). 언어 명단 = students in the 신입 or 재학 population who neither meet the standard nor have an accepted 소명 (a 신입 can appear on both tabs), with the reason from the calculation. 법령 명단 = the 법령 population not counted 소명 후, with why. 장학금 과다수혜 = 소명 후 tuition rows whose 실부담률 is under 30% (or 50%). 국적 심층 분석 rates use the same populations as the indicators. 위험 예측 bands attendance below 85 / 75 / 60%. 만료 임박, 연장 신청, 위험군 and 비자 알림 include visas already expired for 재적 students (shown as "n일 경과"). 신고 처리 lists the form (5) confirmations; a student whose 학적 is 자퇴·제적 is "학적 처리 완료", else "학적 처리 대기". Every 알림 target count comes from `GET /targets`; sending is still not built (preview only, no history). The v2.2 recalc no longer runs on settings save, 전체 재계산 or any upload (the visa upload included), so no new yearly stage-NULL rows or "재계산" audit entries are written; past ones stay. |
| 127 | 국적 counts are 재적 | The 국적 분포 대시보드, the hub 국적별 분포 chart, 심층 분석 and the 국적별 알림 count 재적 students (재학·휴학), like the 비자 summary (#125); before, the 국적 pages counted every uploaded student (graduates and dropouts too). In 심층 분석 the 불법체류율 is the nationality's form (5) students ÷ its 재적 students, the indicator's own denominator; a nationality with no 재적 student stays listed when it has a dropout or 언어 case. 명단 조회 shows 재적 students first and can show every 학적; its 국적 filter lists the nationalities in the data. The made-up 국적별 연도 추이 chart is replaced by a note (no yearly nationality history is stored). The 국적별 알림 발송 언어 follows the chosen nationality (베트남 → 한국어 + 베트남어). |
| 128 | Upload safeguards (WO revision 3, 묶음 A) | **U1**: the 검증 step says what 확정 replaces ("기존 N행이 지워지고 새 파일 M행으로 바뀝니다"; form (1): "기존 학생 N명이 이 파일의 M명으로 바뀝니다" with added/updated/deleted). It warns when rows drop by 30% or more, when form (1) deletes students (with the count of their linked records: 비자, 상담, 등록금 …), and when forms (2)/(8) would replace 소명 typed on the 소명 screen. **U2**: each upload stores a fingerprint of the rows as read (order-free, with the form's options) and the file's SHA-256; the same content as the form's upload now applied is a warning. The fingerprint is of the data, not the bytes, so a file saved again still matches; uploads made before this change have no fingerprint, so the first re-upload after deploy is not flagged. A warned upload needs the checkbox; the server refuses it otherwise (409) and keeps the acknowledged warnings with the upload and its audit row. **U3**: times are stored as exact moments (timestamptz) and shown in Korean time: upload history and results, 감사로그, 사용자 관리 (last login, activity). **U4**: the history shows 현재 적용 중 for each official form's latest upload and 대체됨 for earlier ones; the visa file shows 병합 반영 (it merges by 학번), pre-v2.3 uploads 이전 방식 (병합). The upload screen always says 이 양식은 이전 데이터를 대체합니다 (visa: 기존 자료에 합쳐집니다). |
| 129 | 소명 사유, 법령 사유 3종, 명단 order (WO revision 4: WO-V2, V3, V4) | **V2**: a 등록금 or 법령교육 소명 has a 사유 (`ROW_CLAIM_REASONS`) and a 메모, on the form row (`claim_reason`, `claim_memo`, migration 0034). 기타 needs a 메모 to be saved. They go into the 비고 of the 명단 download as "소명자: 사유 (메모)", and the form (6)/(7) upload reads that text back; re-uploading over typed 사유 needs the tick (#128). The 등록금 list is provisional (F-1). **V3**: 입학 전 이수, 사회통합프로그램 5단계 이상 and 조기적응프로그램 count without a qualifying program, also for a student without a form (7) row (`exemption_records`, indicator `law_edu`); 증빙 is always required and only 소명 후 moves. A form (7) row claimed as 입학 전 이수 must still be completed and hold the required topic. **V4**: 등록금·법령·언어 명단 = 학기, 소명자 first, row order (언어: 학번); 중도탈락 = 학기 ascending. The calculation orders the rows, so the screen, 연번 and download agree; the 소명 screen shows the same 연번. The app does not fill a 명단 into the official workbook, so there is nothing to sort there. **Assumed until the CEO answers**: a 소명 without a 사유 still counts and shows "사유 미입력"; the other 사유 count without 증빙 (school setting); the three 법령 사유 are one line of their own in the program table, not added to a program. |
| 130 | Form texts, 고지액 confirmation, 소명 waivers as a rule (WO revision 4: WO-V6–V11, wireframe 14–16) | **V6**: the 언어 소명 names carry the 사전평가 scores, the ⑤ levels, the 재학 ① condition, the 증빙 deadline of 영어트랙 간주 and "위원회 심의 대상" (영어권, 기타; still counted before the 심의). There is no 사전평가 score field until the CEO answers WO-V5 (2). The accepted English scores are listed from the rules, so NEW TEPS follows the U-01 setting. **V7**: column headers, 소명 유형 and the 법령 checkbox open the official form's own text with its source. The texts are in `frontend/src/data/official-text.json`; `tests/test_official_text.py` compares them with the workbook, ignoring spaces only, so the form's own typo (충촉률) is kept. The 법령 checkbox text is the 편람 wording given in WO-V9. **V8**: the form (6) card asks whether the one amount column is 감면 전 고지액 or 감면 후 납부액. If the 고지액 column's header says 납입액 or 납부액, 확정 is refused until it is confirmed; the answer is tied to that header and kept with the upload. **V9, V10**: 편람 text and pages at the checkbox, the 미입국 line in form (1) (no new column), and the two C-1 rules on 소명 입력 and 공시 대조. **V11**: the 산출 제외 reasons a 소명 can waive are the rule `TUITION_CLAIM_WAIVES` (all of today's reasons, provisional until F-1); the 기준학기 이전 납입 period was already `TUITION_PAY_WINDOW_START`. **Wireframe 14**: the 확정 card compares the file name, rows and students of the current upload with the new file and lists the students form (1) would delete; the history shows the file name (uploads before this have none). |
| 131 | 사전평가 점수, "소명 인정" placement, (10) 공시값 upload, texts (WO revision 7: WO-R3, R4, R6, R7, R9) | **R3**: the separate "소명 인정" line (#129) stays; `LAW_DIRECT_PLACEMENT` = `line` (default) or `program` (added to the first qualifying program). 소계 and the 이수율 are the same either way; provisional until F-6. **R4**: 언어 소명 ③ (신입, 재학) takes a 사전평가 점수 (`exemption_records.pretest_score`, migration 0035), compared with `LANG_NEW_PRETEST_MIN` / `LANG_ENR_PRETEST_MIN` (61·41, 81·61). Below it the row shows "기준 미달" and 소명 후 gets a warning; the save is not blocked and the 소명 still counts, because the CEO asked for a mark only. The score is optional: ③ also covers a completed 사회통합프로그램 level. Form (2) has no column for it, so a re-upload keeps the score while the 소명 code stays. **R6**: 서식 검증 says it is a check, not an upload; 서식 자동값 대조 is marked 관리자·개발자용 and folded for 담당자. **R7**: 학과→계열 is 선택 사항, without the red count. **R9**: the 공시 files are form (10) on 엑셀 업로드, several at once, with 파일 검증 before 확정; replacing typed-in 공시값 or repeating the applied file needs the tick (#128), and the files are in the 업로드 이력. 공시 대조 keeps the results, the 불일치 사유, 직접 입력 and the 학교명 별칭 (the last two are not in wireframe v4 E; kept until the CEO says otherwise). (10) was the number of 내국인 집계 (WO-06), so its number is gone from the screens. **Not built**: WO-R1, until the CEO answers whether a 소명 without 증빙 counts. |
| 132 | 증빙 of a 소명, the 보조 area (WO revision 7: WO-R1; the CEO's three answers of 2026-12-24) | **R1**: a 소명 without 증빙 counts in 소명 후 on every indicator and its row shows "증빙 필요" (answer (가); wireframe v4 B·C said it does not count). This replaces the part of #129 where the three 법령 사유 waited for their 증빙. `CLAIM_EVIDENCE_REQUIRED` now says, per indicator, which 소명 유형 need 증빙 (`all` (default), `none` or their numbers); a 유형 that needs none gets no mark and is not in "증빙 없음 N". `CLAIM_WITHOUT_EVIDENCE` = `count` (default) or `skip` (what #23 called Y). Both can change after F-1. "증빙 없음 N" counts students whose 소명 counts, or would, and still needs 증빙: one that cannot count anyway is left out. Blocking 연도 마감 until it is 0 belongs to WO-R2, Y4 and Y9. **보조**: 공시값 직접 입력 and 학교명 별칭 stay on 공시 대조, in one folded area at the bottom. **(10)**: 내국인 집계 has no number (confirmed). |
| 133 | 호남대형 file and the 열 매핑 preview (WO revision 7: WO-M1, M2; the CEO's sample file of 2026-12-24) | **Two-line header**: when the second line has only texts under titles that span columns, both lines are one name ("From 학기 › 등록금"), also in the saved mapping's key. **Semesters**: the sample names none, so From and To default to the two `TUITION_SEMESTERS` and the 검증 result asks the user to check them; choosing the other side's semester swaps the two. They are not saved with the mapping, because they change every year. A file with a semester column ignores the choice. A side with all its columns blank gives no row. **학번 zeros**: a number whose cell format is only zeros (000000000) keeps them; in any other number cell they are already lost in Excel and cannot be told. **Preview**: the mapping editor is a window (the upload card is too narrow for "beside"), with the file's first 5 rows under A, B, C…; one value per column, taken from the whole file, or "(비어 있음)". **Not changed**: a blank or missing 납부방식 still reads as 완납, and 보완 입력 has no field for it. A saved mapping still needs all column names in the same order; one upload still replaces the whole form. The CEO decides these after the M2 result. |
| 134 | 평가연도 on the raw data (WO-U6, Y2; design WO-U8 stage 1; **waits for the CEO's answers, not deployed**) | **Data**: migration 0036 adds `eval_year` to the 16 tables of form data, 소명, 증빙, 공시 and upload history; existing rows get the school's current 평가연도. The unique keys and the links to students include it, last in the key: the year of a query is a subselect, so 학번 has to come before it for the index to help. **One filter**: `models/years.py` limits every ORM select, update and delete on these tables to `tenants.eval_year` and stamps new objects; Core statements and `insert()` name the year themselves, and an insert without one fails. **Settings**: 신청 트랙, 기준일 and 규모 belong to the year; `switch_year` keeps those of the year being left in `tenant_years` and brings the other year's back. A new year starts with the current values. **데이터 초기화** deletes the current year only. **비자, 비자 변경, 상담, 민원** have no year (question 3 of the design, recommended answer): they stay when a new (1) file drops the student, and the screens show those of students on the current roster. A year without rules still cannot be calculated; opening a new year is stage 3. |

## Open items (not blocking)

- C-1 values typed on the 공시 대조 page (`claimed_dropped`) replace the 소명자 list, so the 불법체류자 check
  (TC-09) does not run on that path. To confirm with 재단 whether typed C-1 values should be limited.
- `/indicators/summary` (no screen reads it) and 인증이력 for imported years still read the v2.2 certification summary;
  the CLI scripts `scripts/recalc_*.py` still run the retired v2.2 recalc. 알림 발송 is preview only until sending is built.
- WO-09 parser has no sample 대학알리미 files and no 17-campus name list; it is tested with synthetic files only.
  4-바-2 총계(A) (dropout tier, U-05) is a settings field.
- WO-16 needs a pilot school's data: run its uploads, then 서식 검증 > 서식 자동값 대조 (all three tracks must show
  불일치 0) and the school's own 02 workbook check.
- Login is email + password (#34). No email sending yet, so there is no "forgot password" link; an admin resets it.
- 보완 입력 copies the choice lists of the 양식 1 / 6 columns from `ieqas/uploads/forms.py` (`/ieqas/missing` gives
  labels only). The server still parses every value, so a drifted list is refused with a message, not stored.
- 재학 enrolled = status 재학 on the basis date (휴학 excluded). 4-바-1 재적 scope is unconfirmed (U-16); a
  mismatch with 공시 raises a warning.
