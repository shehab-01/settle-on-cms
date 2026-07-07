# SettleOn — Full-Stack IEQAS Calculation Audit (v2)

**Scope:** Phase 1-A degree programs (D-2), 4YEAR / COLLEGE / GRAD_SCHOOL. The 5 quantitative
indicators, the aggregation/verdict layer, and every frontend surface that displays or recomputes
those numbers. Both tracks: **CERTIFIED monitoring (인증유지)** and **NOT_CERTIFIED survey (실태조사/미인증대학 심사)**.
**Ground truth:** `2025년도 교육국제화역량 인증제 및 외국인 유학생 유치·관리 실태조사 편람(최종).pdf` (4주기) — cited as *편람 p.N*
(printed page numbers). The CEO file `SettleOn_Project_Instructions_EN.md` is used for intended
scope/architecture only; where it disagrees with the 편람 it is flagged in §1 — cited by section
heading (it has no line numbers in the repo).
**Mode:** investigation only — **no code changed** (at audit time). This file replaces the earlier
backend-only audit and adds the frontend layer, the 편람-vs-CEO conflict list, and a sequenced fix path.

> ## Status update — demo-correctness pass (2026-07-07)
> The certified-track fixes were implemented and verified end-to-end
> (`backend/scripts/verify_calc_check.py`: 19/19 anchor assertions; `verify_illegal_stay.py`:
> 1278/1278 parity cases; tuition/dropout/law-ed/language boundary scripts all green; frontend `tsc` clean).
>
> **FIXED:** #2 (LANG denominators — ENROLLED→재적, NEW→신입 baseline w/ row-count fallback),
> #6 (dropout→overstay relaxation via RELAXED threshold rows + summary reconciliation),
> #8 (blanket 5% → banded INVESTIGATION_RISK rules; anchor now NORMAL),
> #9 partial (생활비지원액 column added to tuition template/model/calc; 입학금/전형료 remains an upload convention),
> #11 (KIIP/세종/TOEFL/LANG_PROG level gating per 편람 p.52/54),
> #12 partial (최근-1년 / 3.1–2.28 date windows; 2학기-미만 exclusion still open = D10),
> #13 partial (client engine banded to match DB; still duplicated — endpoint later),
> #14 partial (illegal-stay page fake TREND/COMPARE → live summary/trends; home demo cards still static = D11),
> #15 partial (indicators page uses `core.required` + dynamic totals; survey-track UI still absent),
> #18 (eval_year → api/config + tenant.eval_year setting), #19 (risk colors unified),
> #20 ("현재 적용" derived from tenant_context), #21 (law-ed subtitle from threshold_label),
> #22 (follows #2), #23 partial (settings gains 신입 유학생 수 + 평가연도), #26 (calc-check.md updated).
>
> **STILL OPEN:** #1/#3/#4/#5 (NOT_CERTIFIED survey branch + VIDEO_LECTURE_CAP — not needed for the
> certified-track demo; do NOT flip the demo tenant to 미인증), #7 (17조의3 — inputs absent),
> #10 (일반대 대학원 tuition scoping = D6), #16 (졸업요건화 flag = D4), #17 (NULL-차수 bypass = D9),
> and the remaining partials above.

## Files audited

Backend: [rule_engine.py](backend/api/services/rule_engine.py), [recalc.py](backend/api/services/recalc.py),
[summary.py](backend/api/services/summary.py), [risk.py](backend/api/services/risk.py),
[routers/indicators.py](backend/api/routers/indicators.py), [routers/language.py](backend/api/routers/language.py),
[routers/admin.py](backend/api/routers/admin.py), [upload_schemas.py](backend/api/services/upload_schemas.py),
[models/foundation.py](backend/models/foundation.py), [models/domain.py](backend/models/domain.py),
[models/rule_engine.py](backend/models/rule_engine.py), all of [seeds/](backend/seeds/),
[docs/calc-check.md](backend/docs/calc-check.md).
Frontend: [lib/rule-engine.ts](frontend/src/lib/rule-engine.ts), [lib/api/indicators.ts](frontend/src/lib/api/indicators.ts),
[lib/api/tenant.ts](frontend/src/lib/api/tenant.ts), [components/common/indicator-dashboard.tsx](frontend/src/components/common/indicator-dashboard.tsx),
[components/illegal-stay/rule-simulator.tsx](frontend/src/components/illegal-stay/rule-simulator.tsx),
dashboard pages (indicators / illegal-stay / dropout / tuition / language / law-education / history / settings / home),
[components/home/*](frontend/src/components/home), [data/home.ts](frontend/src/data/home.ts).

---

## 1. Conflicts — 편람 (PDF, authoritative) vs CEO instructions file

| # | Topic | 편람 says | CEO file says | Where it leaked into code |
|---|---|---|---|---|
| C1 | "Investigation risk" 5% | **No blanket 5% rule.** The 미인증 심사 기본요건 is *banded*: 4YEAR <20명→≥2명, 20–30→≥3명, ≥30→≥5%; COLLEGE/GRAD <20→≥2명, 20–30→≥3명, 30–300→**≥8%**, ≥300→≥5% (편람 p.105–106). The "실태조사 불법체류율 5%" figure appears only as a headline in the 4주기 변경사항 summary (p.9). Small schools are judged by COUNT, not %. | § *A. Illegal Overstay Rate*: "Investigation Risk Threshold: ≥ 5% (applies to all school types)" + the 3-level risk classification. | Seeded as an unbanded `RiskStatusRule GTE 5%` ([seeds/illegal_stay.py:140-155](backend/seeds/illegal_stay.py#L140-L155)); hardcoded in [rule-engine.ts:88-91](frontend/src/lib/rule-engine.ts#L88-L91); shown as fact ("실태조사 위험기준 5.0% 이상") in [illegal-stay/page.tsx:63-69](frontend/src/app/(dashboard)/dashboard/illegal-stay/page.tsx#L63-L69). See finding **#8**. |
| C2 | `passed` semantics for NOT_CERTIFIED | (no prescription — the PDF states fail-criteria directions) | § *Judgment Engine* warning: "the caller must interpret `passed = true` as **'deficiency condition met'**" (comparator inverted). | The implementation deliberately did the **opposite** (better) normalization: NOT_CERTIFIED thresholds are seeded so `passed=true` = "not deficient" ([seeds/tuition.py:4-14](backend/seeds/tuition.py#L4-L14), [seeds/law_education.py:8-9](backend/seeds/law_education.py#L8-L9), [seeds/language.py:12-14](backend/seeds/language.py#L12-L14), illegal-stay `LT` rows). Consistent today — but any engineer following the CEO doc verbatim would invert it. Document the invariant. |
| C3 | Rules the CEO file **omits** entirely (and which are therefore missing from the code) | (a) dropout-pass → 불법체류율 relaxed to <3% (<4% if 재적<200) (p.18, 19, 22, 24 footnotes); (b) 국내 체류 유학생 단순 동영상 수업 30% 상한 규정 as a **survey core** (p.105, 111); (c) survey verdict = 기본요건 미달 **or** 핵심지표 5개 중 3개 이상 부실 → 비자심사강화대학 (p.102, 105); (d) LANG_NEW and LANG_ENROLLED as **two separate** survey cores (p.105); (e) 출입국관리법 시행규칙 17조의3②5호 auto-designation (p.18, 31, 106); (f) 장학금 중 '실질적 생활비 지원 금액' 제외 (p.38); (g) per-applicant-type KIIP/세종 alternative levels (p.52, 54). | Absent from the CEO file. | Findings **#3, #5, #6, #7, #9, #11** and the survey path **#1**. |
| C4 | Risk-classification order | (heuristic — not in PDF) | § *Judgment Engine* `classifyRiskStatus`: COUNT-band failure → `CERTIFICATION_RISK` checked **before** ratio rules. | Backend checks the INVESTIGATION ratio rule **first** ([rule_engine.py:155-186](backend/api/services/rule_engine.py#L155-L186)), so a COUNT-band school failing with ratio ≥5% gets `INVESTIGATION_RISK` where the CEO pseudocode yields `CERTIFICATION_RISK`. Internal inconsistency, folded into **#8**. |
| C5 | Schema typo | — | DDL UNIQUE constraint references `applicator_type` (typo). | Already fixed in the real schema: `applicant_type` with `NULLS NOT DISTINCT` ([models/rule_engine.py:98-108](backend/models/rule_engine.py#L98-L108)). No action. |
| C6 | CERTIFIED language sub-conditions | **Monitoring** (인증유지, p.24): 신입/재학 **각 40%** — no 졸업요건 condition. **신규인증** (p.48, 51): 신입 + 재학 + 공인언어능력 **졸업요건 반영** all three must hold. | § *E. Certified Language*: "all three sub-indicators must pass … graduation requirement policy". | Code models the monitoring version (NEW ∧ ENROLLED only, [summary.py:167-169](backend/api/services/summary.py#L167-L169)). Whether the 졸업요건 flag is needed depends on which track SettleOn's CERTIFIED path represents → decision **D4**, finding **#16**. |

---

## 2. Where it's wrong

Severity: **BLOCKER** = verdict wrong/impossible today · **HIGH** = wrong number or wrong regulatory claim on some real input · **MED** = wrong under specific data/config · **LOW** = cosmetic/doc.

| # | Layer | Indicator / Area | Current logic (file:line) | Correct per 편람 | Sev |
|---|---|---|---|---|---|
| 1 | BE | Aggregation — survey track | `certification_summary` never reads `tenant.certification_status`; it always runs the CERTIFIED test (기본요건 + ≥3-of-4 core, `CORE_REQUIRED=3`) and returns only `certified: bool`. [summary.py:36](backend/api/services/summary.py#L36), [summary.py:161-181](backend/api/services/summary.py#L161-L181). No 비자심사강화/컨설팅/비자정밀심사 outcome exists anywhere (grep: 0 hits). | NOT_CERTIFIED requires a **different test**: 기본요건(banded 불법체류율) + **5 cores** (등록금, 한국법령, 동영상 상한 규정, 언어-신입, 언어-재학); 기본요건 해당 **or** ≥3-of-5 부실 → 비자심사강화대학 (편람 p.102, 105–106). | **BLOCKER** |
| 2 | BE | LANGUAGE — denominators | `_topik_counts` divides by the **count of uploaded `TopikScore` rows** per applicant_type. [recalc.py:315-350](backend/api/services/recalc.py#L315-L350) (denom at [318-328](backend/api/services/recalc.py#L318-L328)). Anchor: ENROLLED = 1/3 = 33.33% instead of 1/10 = 10%. At the 2026 survey bar (15%): 33.3% → "not deficient", true 10% → **deficient** — the verdict flips. [docs/calc-check.md:75](backend/docs/calc-check.md#L75) even canonizes the wrong 1/3. | ENROLLED denominator = **재적 유학생 수** (Apr 1) → `tenant.enrollment_count` (편람 p.51–52: 정보공시 4-바-1 그대로, 분모에 전체 학생 명단 기재). NEW denominator = **신입 유학생 수** (직전년도 2학기 + 평가연도 1학기 신·편입 전원), not the uploaded-row count (p.51). | **BLOCKER** |
| 3 | BE | 동영상 수업 상한 규정 (VIDEO_LECTURE_CAP) | Absent — no indicator code, seed, tenant flag, or upload column anywhere (grep "VIDEO\|동영상": 0 hits). The survey 3-of-5 test is structurally impossible. | One of the five survey cores: "학교 규정 존재 여부" P/F ('25년은 운영실적 제출로 갈음 가능) (편람 p.105, 111). **Cannot compute — input absent** (needs a per-tenant boolean + evidence). | **BLOCKER** |
| 4 | BE | Dropout — wrong track wiring | `core_flags` always includes `dropout` for every tenant [summary.py:173-178](backend/api/services/summary.py#L173-L178); the seed is CERTIFIED-only [seeds/dropout.py:36-40](backend/seeds/dropout.py#L36-L40), so for a NOT_CERTIFIED tenant `recalc_dropout` raises "no threshold matched" [recalc.py:186-187](backend/api/services/recalc.py#L186-L187) and dropout silently counts as a permanently-failed core (+ a standing error in `recalc_all`). | 중도탈락률 is a CERTIFIED-monitoring core **only**; it does not appear in the 미인증 심사 지표 (편람 p.24 vs p.105). It must not participate in the survey verdict. | HIGH |
| 5 | BE | LANGUAGE — one core vs two | NEW ∧ ENROLLED collapsed into a single `language` flag for all tenants [summary.py:167-169](backend/api/services/summary.py#L167-L169), counted once [summary.py:177](backend/api/services/summary.py#L177). | Correct for CERTIFIED monitoring (각 40%, both must hold). For the survey, 언어(신입) and 언어(재학) are **two independent cores** of the five (편람 p.105 rows 4–5). | HIGH |
| 6 | BE | Cross-indicator: dropout-pass → overstay relaxation | Absent. `evaluate_illegal_stay` judges standalone [rule_engine.py:189-217](backend/api/services/rule_engine.py#L189-L217); summary never revisits the mandatory verdict. | "중도탈락률 지표 통과 대학의 경우 학위과정 불법체류율 **3% 미만(재적생 수 200명 미만 시 4%)** 시 통과 가능" (편람 p.18, 19 for 신규인증; the monitoring table p.24 carries the same 기본요건 footnote structure). A school failing its COUNT/ratio band but under 3%/4% with dropout passing must still pass the 기본요건. | HIGH |
| 7 | BE | 17조의3②5호 auto-designation | Absent (grep "17조\|초청": no calc hits). | 최근 1년간 학위과정 **10인 이상 초청** & 피초청 외국인의 **과반수(50% 초과) 불법체류** → 기본요건 충족 여부와 무관하게 비자정밀심사대학 지정 (편람 p.18, 31, 106). **Cannot compute — inputs absent** (invited count, overstays among invitees). | HIGH |
| 8 | BE+FE | ≥5% blanket INVESTIGATION_RISK | Unbanded `GTE 5%` rule (school_type/min/max all NULL) [seeds/illegal_stay.py:140-155](backend/seeds/illegal_stay.py#L140-L155); `classify_risk` applies it **before** any COUNT-band consideration [rule_engine.py:164-186](backend/api/services/rule_engine.py#L164-L186). **Anchor misfire:** 1 확정 / 10 재적 → mandatory **PASS**, yet ratio 10% ≥ 5% → `INVESTIGATION_RISK`; the UI then paints the passing indicator red ("MOE field investigation" framing): `toneFor` → "bad" [indicator-dashboard.tsx:50-54](frontend/src/components/common/indicator-dashboard.tsx#L50-L54), red pill [:64-70](frontend/src/components/common/indicator-dashboard.tsx#L64-L70), and a hardcoded "실태조사 위험기준 5.0% 이상" KPI [illegal-stay/page.tsx:63-69](frontend/src/app/(dashboard)/dashboard/illegal-stay/page.tsx#L63-L69). Duplicated in the client engine [rule-engine.ts:88-91](frontend/src/lib/rule-engine.ts#L88-L91). | 편람 p.105–106: the survey fail line is banded — COUNT for <30명 schools, **8%** for COLLEGE/GRAD 30–300, 5% only for 4YEAR ≥30 / others ≥300. A blanket 5% both **contradicts the ≥8% band** (flags a compliant 6% COLLEGE) and **nonsensically fires on COUNT-band schools** (any 1 overstay in ≤20 students). Either band it to the survey table or label it explicitly as a SettleOn early-warning heuristic — never as the MOE 실태조사 기준. | HIGH |
| 9 | BE | Tuition — scholarship over-subtraction | Net = `tuition_paid − scholarship` for **all** scholarship [recalc.py:265-282](backend/api/services/recalc.py#L265-L282); the upload schema has a single 장학금수혜액 column [upload_schemas.py:315-324](backend/api/services/upload_schemas.py#L315-L324). 미납 exclusion ✅ (`registered` flag, [recalc.py:277-279](backend/api/services/recalc.py#L277-L279)). 입학금/전형료 have no column — exclusion relies on upload discipline. | 편람 p.37–38: 장학금 = **교내** 장학금만, and '실질적 생활비 지원 금액'(e.g. 기숙사비 대납) is **excluded from 장학금** (i.e. must NOT be subtracted); 입학금·전형료 등록금 산정 불포함. Subtracting living-cost support deflates the foreign average → deflates the ratio → false FAIL (a certified METRO school at a true 81% can display 78%). **Needs a data split** — no field distinguishes scholarship kinds. | HIGH |
| 10 | BE | Tuition — 일반대 대학원 scoping | All tuition rows of the tenant are averaged; the docstring admits "GRAD-school exclusion … not applied in MVP" [recalc.py:253-258](backend/api/services/recalc.py#L253-L258). `Student.degree_program` exists [models/domain.py:52](backend/models/domain.py#L52) but is unused here. | 일반대학의 대학원은 등록금 부담률 평가에서 **제외**; 대학원대학은 포함 (편람 p.18, 37). For a 4YEAR tenant, graduate-program students must be excluded from both averages' scope. | HIGH |
| 11 | BE | Language — alternative credentials auto-qualify | Any `competency_type != 'TOPIK'` row counts as meeting, at **any** level [recalc.py:332-349](backend/api/services/recalc.py#L332-L349); `recognized_level` [models/domain.py:291](backend/models/domain.py#L291) is never read. | 편람 p.52, 54 (and p.83): alternatives qualify only at specific levels **per applicant type** — KIIP: 신입 3단계 이수/사전평가 61+ · 재학 4단계/81+ (COLLEGE: 2단계/41+ · 3단계/61+); 세종학당: 신입 중급1 · 재학 중급2 (COLLEGE: 초급2 · 중급1); TOEFL 530/iBT 59 is track-gated (영어트랙). A KIIP-3단계 ENROLLED student at a 4YEAR currently counts but must not. | HIGH |
| 12 | BE | Evaluation time windows | 불법체류: counts **all** confirmations ever, no `confirmed_date` filter [recalc.py:130-141](backend/api/services/recalc.py#L130-L141). 중도탈락: counts **all** `DropoutRecord` rows, no window [recalc.py:169-176](backend/api/services/recalc.py#L169-L176). Correct only while the DB holds exactly one evaluation period; multi-year data inflates both numerators. | 불법체류율: 최근 1년간 발생한 불법체류자 (편람 p.31). 중도탈락률: '24.3.1–'25.2.28 window ÷ '24.4.1 재적 (p.49). Also unmodeled: "2학기 미만 수료자 중도탈락 제외 가능(불법체류자는 제외 불가)" (p.49–50) — needs a semesters-completed input. | HIGH |
| 13 | FE | Duplicate client rule engine | Full hardcoded threshold table + verdict + 5% risk re-implemented in TS: [rule-engine.ts:22-49](frontend/src/lib/rule-engine.ts#L22-L49), [:79-102](frontend/src/lib/rule-engine.ts#L79-L102); consumed by the simulator [rule-simulator.tsx:17-52](frontend/src/components/illegal-stay/rule-simulator.tsx#L17-L52). The DB seed was transcribed *from this file* ([seeds/illegal_stay.py:4-6](backend/seeds/illegal_stay.py#L4-L6)) — two sources of truth that will drift the moment a threshold row is edited in the DB. Violates the no-hardcoding principle (CEO § Rule Engine First). | Frontend must not re-derive regulatory verdicts. The simulator should call a backend simulate endpoint (or fetch the threshold rows) so the DB rulebook is the single source. | HIGH |
| 14 | FE | Fabricated numbers presented as live | (a) Illegal-stay page: hardcoded monthly TREND and a "현재 적용 / 산출값" column showing fake current values 1.8% / 5.2% / 88% / 72% / 38% + fake 기준 strings [illegal-stay/page.tsx:18-40](frontend/src/app/(dashboard)/dashboard/illegal-stay/page.tsx#L18-L40), rendered at [:102-115](frontend/src/app/(dashboard)/dashboard/illegal-stay/page.tsx#L102-L115). (b) Home: readiness score, status segments, per-indicator bars all from static `DEMO_SCENARIOS`/`READINESS_BARS` [data/home.ts:6-8](frontend/src/data/home.ts#L6-L8), [readiness-card.tsx:8-11](frontend/src/components/home/readiness-card.tsx#L8-L11), [status-row.tsx:11-12](frontend/src/components/home/status-row.tsx#L11-L12); header pill "인증유지대학" and "강서대학교 · 2026년 평가 기준" hardcoded [dashboard/page.tsx:16-17](frontend/src/app/(dashboard)/dashboard/page.tsx#L16-L17). | Display surfaces must show backend results (or be visibly labeled demo). A staff member reading "현재 산출값 1.8%" next to real KPI cards cannot tell fabricated from computed. | HIGH |
| 15 | FE+BE | No survey-track UI / hardcoded "N of M" | "핵심지표 (4개 중 3개 이상 충족)" hardcoded [indicators/page.tsx:134](frontend/src/app/(dashboard)/dashboard/indicators/page.tsx#L134) (ignores `core.required` which the API already sends); "met / 5 충족" hardcodes 5 [:102](frontend/src/app/(dashboard)/dashboard/indicators/page.tsx#L102), [:115](frontend/src/app/(dashboard)/dashboard/indicators/page.tsx#L115). History year titles are certified-framed server-side ("정량지표 X/5 충족 · 인증 기준 충족") [routers/indicators.py:117-125](backend/api/routers/indicators.py#L117-L125). Zero UI vocabulary for 부실/비자심사강화/컨설팅/비자정밀심사. | The survey track renders a different test (5 cores, ≥3 **부실** = designation) and different outcomes (비자심사강화 → 컨설팅/비자정밀심사, 편람 p.104). Blocked on #1; the frontend work is real and currently zero. | HIGH |
| 16 | BE | CERTIFIED language — 졸업요건화 sub-condition | Not modeled; summary ANDs only NEW ∧ ENROLLED [summary.py:167-169](backend/api/services/summary.py#L167-L169) (the recalc docstring defers to summary, [recalc.py:353-362](backend/api/services/recalc.py#L353-L362)). | Monitoring (p.24) doesn't require it; 신규인증 (p.48) requires 신입+재학+**졸업요건 반영** all three. If SettleOn's CERTIFIED path must cover 신규인증, a tenant policy flag is required. → decision **D4**. | MED |
| 17 | BE | Law-ed — NULL-차수 bypass & session rules | Completions with `session_no IS NULL` count **without** the mandatory-topic check [recalc.py:207-225](backend/api/services/recalc.py#L207-L225) — an upload omitting 차수 smuggles every completion past the filter. No check that a qualifying session is ≥1시간 (`LawEducationSession.hours` unused) or that ≥1 session/yr exists at all. | 편람 p.41: 성폭력·성매매·가정폭력 필수 포함, **1시간 이상**, 연 1회 이상 — completions tied to a non-covering 차수 are excluded (the seed/demo proves the linked path works; the NULL path defeats it). | MED |
| 18 | BE+FE | eval_year not a setting | `EVAL_YEAR = 2026` duplicated as a constant in 5+ routers: [indicators.py:34](backend/api/routers/indicators.py#L34), [admin.py:21](backend/api/routers/admin.py#L21), [language.py:22](backend/api/routers/language.py#L22), [notifications.py:24](backend/api/routers/notifications.py#L24), [student_records.py:41](backend/api/routers/student_records.py#L41). Not in the settings UI ([lib/api/tenant.ts:15-25](frontend/src/lib/api/tenant.ts#L15-L25)). Year selection itself works: LANGUAGE has 2025+2026 rows [seeds/language.py:43-57](backend/seeds/language.py#L43-L57) and `resolve_threshold` picks `effective_year <= eval_year` desc [rule_engine.py:89-101](backend/api/services/rule_engine.py#L89-L101). | The active evaluation year changes the NEW bar (30→40%) and the survey language bar (10→15%) (편람 p.48, 105). It must be one explicit, configurable value, not 5 constants. | MED |
| 19 | FE | Risk color mapping inconsistent/inverted | Simulator: `CERTIFICATION_RISK` = **red**, `INVESTIGATION_RISK` = orange [rule-simulator.tsx:23-27](frontend/src/components/illegal-stay/rule-simulator.tsx#L23-L27). Dashboard badge: `INVESTIGATION_RISK` = red, others orange [indicator-dashboard.tsx:64-70](frontend/src/components/common/indicator-dashboard.tsx#L64-L70). | Per the risk color system (CEO § UX, RISK/red = MOE field investigation), the simulator's mapping is backwards; the two components disagree on the same enum. | MED |
| 20 | FE | Tuition page — "현재 적용" pinned wrong | Static CRITERIA table with "70% 이상 ← 현재 적용" hardcoded on the 비수도권 row [tuition/page.tsx:14-18](frontend/src/app/(dashboard)/dashboard/tuition/page.tsx#L14-L18) — ignores `tenant_context.region` (a METRO tenant is told its bar is 70% when it is 80%). NOT_CERTIFIED bars (60/50%) absent from the table. | Derive the highlighted row from `summary.tenant_context` + `basis_label` (both already returned by the API). | MED |
| 21 | FE | Law-ed page — hardcoded certified bar | Subtitle "연 1회 이상 / 60% 이상 (인증유지)" hardcoded [law-education/page.tsx:19](frontend/src/app/(dashboard)/dashboard/law-education/page.tsx#L19) — wrong for a NOT_CERTIFIED tenant (40% bar); the correct `threshold_label` is already in the payload. | Read `threshold_label`/`basis_label` from the summary. | MED |
| 22 | FE | Language "n명 / N명" shows wrong N | `numDenom` renders numerator/denominator verbatim [indicator-dashboard.tsx:56-59](frontend/src/components/common/indicator-dashboard.tsx#L56-L59), used on language cards [:123-149](frontend/src/components/common/indicator-dashboard.tsx#L123-L149) — so the UI displays the uploaded-row denominator from #2 (e.g. "1명 / 3명" instead of "1명 / 10명"). | Follows #2 automatically once the backend denominator is fixed; verify the label afterwards. | MED (dup of #2 surfacing) |
| 23 | FE | Settings — missing calc inputs | Captured: school_type, certification_status, region, enrollment_count, domestic_avg_net_tuition ✅ [lib/api/tenant.ts:15-25](frontend/src/lib/api/tenant.ts#L15-L25). **Not capturable anywhere:** eval_year (#18), 신입 유학생 수 (NEW denominator, #2), 동영상 상한 규정 여부 (#3), 언어 졸업요건화 여부 (#16), 초청 인원/피초청 불법체류 수 (#7). | Every calculation input the engine depends on must be settable; five are not. | MED |
| 24 | BE | Rounding vs judging | `passed` is judged on the unrounded Decimal, then `calculated_value` is stored quantized HALF_UP to 2dp [recalc.py:46-47](backend/api/services/recalc.py#L46-L47), [:63](backend/api/services/recalc.py#L63). A true 1.996% stores/displays "2%" beside "2% 미만 · 충족" — judgment is correct, display can contradict the label. Frontend does not re-round across thresholds (meter `fill()` rounds bar width only, [indicators/page.tsx:36-41](frontend/src/app/(dashboard)/dashboard/indicators/page.tsx#L36-L41)). | Judge-then-round is the right order (keep it); consider one more display decimal near a boundary. | LOW |
| 25 | FE | Static reference tables | Language REQ table [language/page.tsx:15-18](frontend/src/app/(dashboard)/dashboard/language/page.tsx#L15-L18) matches the 편람 but is not tenant-scoped (shows both school types, fine as reference). | Informational; acceptable if clearly reference material. | LOW |
| 26 | Doc | calc-check.md canonizes wrong denominator | Expected result "ENROLLED 1/3 = 33.3%" [docs/calc-check.md:75](backend/docs/calc-check.md#L75) bakes finding #2 into the project's own verification doc. | Update alongside #2 or the fix will look like a regression. | LOW |

### Verified correct (no action)

| Area | Check | Evidence |
|---|---|---|
| Illegal-stay bands | [min, max) at 30/50/100/150/300/1000, both tracks, all 3 school types | `min ≤ count`, `max > count` [rule_engine.py:84-88](backend/api/services/rule_engine.py#L84-L88); seed values match 편람 p.18–19 (CERTIFIED) and p.105–106 (NOT_CERTIFIED, incl. the COLLEGE/GRAD 30–300 → 8% band) [seeds/illegal_stay.py:46-73](backend/seeds/illegal_stay.py#L46-L73) |
| Illegal-stay numerator | 확정-only (미확정 excluded) | [recalc.py:130-141](backend/api/services/recalc.py#L130-L141); flag modeled [models/domain.py:92-95](backend/models/domain.py#L92-L95) |
| Dropout tiers | <8/7/6.5/6 (4YR·GRAD), COLLEGE +1%p, RATIO/LT | [seeds/dropout.py:33-40](backend/seeds/dropout.py#L33-L40) = 편람 p.18, 24 |
| Tuition bars | CERTIFIED METRO 80 / NON_METRO 70 / COLLEGE 70; NOT_CERTIFIED 60 / 50 | [seeds/tuition.py:38-51](backend/seeds/tuition.py#L38-L51) = 편람 p.24, 105 |
| Law-ed bars | 60% / 40% universal | [seeds/law_education.py:35](backend/seeds/law_education.py#L35) = 편람 p.24, 105 |
| Language bars & grades | NEW '25 30 → '26 40, ENROLLED 40; survey '25 10 → '26 15; TOPIK 3/4 (4YR·GRAD), 2/3 (COLLEGE) | [seeds/language.py:38-57](backend/seeds/language.py#L38-L57) = 편람 p.48, 51, 105 footnote *** |
| `passed` invariant | Not overloaded — NOT_CERTIFIED rows normalized to "pass = not deficient"; all consumers ([summary.py](backend/api/services/summary.py), [notifications.py:83-96](backend/api/routers/notifications.py#L83-L96), frontend badges) read it consistently | See conflict C2 — keep and document the invariant |
| Tuition 미납 exclusion | `registered=false` rows excluded | [recalc.py:277-279](backend/api/services/recalc.py#L277-L279); proven in [docs/calc-check.md:88-92](backend/docs/calc-check.md#L88-L92) |
| Frontend verdict fields | Indicator pages read `passed`/`value_label`/`threshold_label` from the API, no client re-derivation of pass/fail (outside the simulator, #13) | [indicator-dashboard.tsx](frontend/src/components/common/indicator-dashboard.tsx), dropout/tuition/language/law-ed pages |

---

## 3. Sanity anchor — both layers, current code

Certified · 4YEAR · METRO · 재적 10 · 국내 평균 4,000,000 · 1 확정(+1 미확정) · 2 dropouts · 6 valid law completions · foreign net avg 3,280,000 · NEW 2/3 · ENROLLED 1 qualified.

| Indicator | Expected | Backend today | Frontend today |
|---|---|---|---|
| 불법체류율 | COUNT 1 ≤ 1 → **PASS**, no investigation flag (survey line for a <20-student 4YEAR is ≥2명) | value ✅ PASS, **but** `INVESTIGATION_RISK` fires (10% ≥ blanket 5%) → finding #8 | Red pill + "bad" tone on a **passing** mandatory indicator; "실태조사 위험기준 5.0% 이상" KPI asserts the heuristic as MOE fact |
| 중도탈락률 | 2/10 = 20% → FAIL | ✅ 20% FAIL (denominator = enrollment_count) | ✅ displays backend result |
| 한국법령 | 6/10 = 60% → PASS | ✅ (valid-차수 filter works when 차수 is linked; NULL-차수 bypass is #17) | ✅ |
| 등록금 | 82% ≥ 80 → PASS | ✅ (미납 excluded) | "현재 적용" row on the tuition page claims 비수도권 70% for this METRO tenant (#20) |
| 언어 NEW | 2/3 = 66.7% ≥ 40 ('26) → PASS | ✅ **by coincidence** — denominator = 3 uploaded rows happens to equal the new-student count | shows n/N from rows |
| 언어 ENROLLED | **1/10 = 10%** < 40 → FAIL | ❌ computes 1/(ENROLLED rows). With 3 rows: 33.3% (wrong value, still FAIL at 40). With only the 1 qualified row uploaded: **100% → PASS and the whole certification flips to CERTIFIED** | displays the wrong denominator (#22) |
| Verdict | mandatory PASS + core 2/4 → **NOT CERTIFIED** | matches only while the ENROLLED upload happens to contain enough rows; verdict is data-entry-dependent, not rule-dependent | "X / 5 충족", "4개 중 3개" — correct copy for this tenant, hardcoded for all others |

Same anchor under **NOT_CERTIFIED**: no verdict is computable at all — dropout recalc errors (#4), the survey test doesn't exist (#1), one core is missing (#3), and language rates use the wrong denominators at exactly the bars (10/15%) where it flips deficiency (#2).

---

## 4. Correct path (dependency-sequenced target design)

**Stage 0 — decisions & missing inputs (see §5b; nothing below its dependency should merge first)**

**Stage 1 — right numbers per indicator** *(fix denominators/numerators before touching aggregation, or the new verdicts inherit wrong values)*
1. **LANG_ENROLLED denominator → `tenant.enrollment_count`** ([recalc.py:_topik_counts](backend/api/services/recalc.py#L315-L350)). Code-only, anchor-backed. Update [docs/calc-check.md:75](backend/docs/calc-check.md#L75) in the same change (#26).
2. **LANG_NEW denominator → 신입 유학생 수** from the D2 source (new tenant field, or derived from `Student.admission_ym` ∈ {직전 2학기, 당해 1학기}).
3. **Alternative-credential gating** (#11): map `competency_type` × `recognized_level` × applicant_type × school_type against the 편람 p.52/54 table (seedable as data — extend `required_grade` or a companion table); stop treating "non-TOPIK" as auto-qualified.
4. **Date windows** (#12): filter 불법체류 confirmations to the trailing-12-months window and dropout records to the 3.1–2.28 window derived from the authoritative eval_year (Stage 2.5). 2학기-미만 exclusion waits on D10.
5. **Tuition** (#9, #10): add the scholarship split (D5) and subtract only qualifying 장학금; scope rows by `degree_program` per D6.

**Stage 2 — complete the indicator set & config**
6. **Seed `VIDEO_LECTURE_CAP`** as a P/F indicator + tenant boolean (D3) so the survey core set can exist. Shape: `judge_type='FLAG'` (or COUNT 1/0 with GTE 1), certification-scoped like the others, evidence attachable.
7. **졸업요건화 flag** (D4) if the 신규인증 track is in scope — third AND term for CERTIFIED language.
8. **eval_year single source** (#18): one config value (tenant column or app setting), surfaced in Settings, consumed by every router; delete the five constants.

**Stage 3 — aggregation & verdict** *(after Stages 1–2 so the branch consumes correct inputs)*
9. **Branch `certification_summary` on `certification_status`.** CERTIFIED: keep 기본요건 + ≥3-of-4 (already correct). NOT_CERTIFIED: 기본요건(banded) + 5 cores {tuition, law-ed, video-cap, LANG_NEW, LANG_ENROLLED}; output `deficient_count`, `designation ∈ {NONE, 비자심사강화}` (컨설팅/비자정밀심사 split is a 위원회 decision — model as designation + severity field). Exclude dropout from the survey test (#4, #5); keep `passed`-means-not-deficient and count deficiencies as `not passed`.
10. **Cross-indicator reconciliation step** (#6): after core results, if dropout passed and the mandatory failed, re-test 불법체류율 against the relaxed bar (3%, or 4% when 재적 < 200) — store the relaxed bars as threshold rows (`note='DROPOUT_RELAXED'`) so it stays data-driven.
11. **17조의3 override hook** (#7): once D7 inputs exist, short-circuit to 비자정밀심사 designation when invited ≥10 and >50% of invitees overstaying, regardless of all other results.
12. **Risk classification** (#8): replace the blanket 5% rule with either (a) banded rules mirroring the survey table, or (b) an explicitly-labeled SettleOn heuristic that never fires for COUNT-band schools and is rendered as early-warning, not as MOE status. Align the COUNT-fail ordering with whichever policy D8 picks.

**Stage 4 — frontend** *(after Stage 3 defines the payload)*
13. Delete/derive the client threshold table (#13): simulator calls a backend `/simulate` endpoint (or fetches threshold rows); `lib/rule-engine.ts` stops being a source of truth.
14. Replace hardcoded copy with API fields: `core.required`, total core count, `threshold_label`, `basis_label`, tenant region/cert pills (#15, #20, #21; [indicators/page.tsx:102/115/134](frontend/src/app/(dashboard)/dashboard/indicators/page.tsx#L134), [dashboard/page.tsx:16-17](frontend/src/app/(dashboard)/dashboard/page.tsx#L16-L17)).
15. Survey-track UI (#15): 부실 vocabulary, "5개 중 N개 부실" meter, designation banner (비자심사강화/컨설팅/비자정밀심사), history badges per track.
16. Fix risk color mapping to one shared map (#19); remove or clearly demo-label the fabricated TREND/COMPARE and home DEMO numbers, or wire them to `/indicators/summary` + `/trends` (#14).
17. Settings gains the new inputs (#23): eval_year, 신입 수, 동영상 규정 여부, 졸업요건화 여부, 초청 관련 counts.

---

## 5. Fix now vs needs a decision

### (a) Unambiguous, anchor/편람-backed, code-only — can start on approval
- **#2 (ENROLLED half)** — denominator → `enrollment_count` (+ #22 UI, #26 doc follow).
- **#4, #5** — dropout out of the survey set; language as two survey cores (lands inside the #1 branch).
- **#1** — survey branch skeleton (기본요건 + core counting + designation output). Fully specified by 편람 p.102–106; only the video-cap core (D3) is blocked, and the branch can ship treating it as "no data" until the input exists.
- **#6** — relaxation step; bars (3%/4%, 재적 200) are in the 편람, expressible as data rows + one summary step.
- **#8 option (a)** — band the risk rule to the survey table (pure seed + `classify_risk` bucket logic, both already support bands). Choosing option (b) instead is D8.
- **#12 windows** — date filters once eval_year is authoritative (#18, also code-only).
- **#11** — the level matrix is printed in the 편람 (p.52/54); implementable as seed data + numerator predicate. (Data-quality caveat: `recognized_level` must actually be populated by uploads.)
- **#13, #15 (copy), #18, #19, #20, #21** — frontend/config mechanics with existing API fields.
- **#24** — no change needed beyond optional display precision.

### (b) Needs a product / data decision first (the decision, and the missing input)
| ID | Decision | Missing input |
|---|---|---|
| D2 (#2 NEW half) | Source of 신입 유학생 수: explicit baseline field vs derivation from `Student.admission_ym` (편입 포함 — admission_ym alone can't distinguish 편입) | New-student total per eval window |
| D3 (#3) | Model 동영상 30% 상한 규정 as tenant boolean + evidence, or as an uploaded 규정 document with reviewer confirmation ('25 대체: 운영실적) | The flag itself — **cannot compute today** |
| D4 (#16) | Which CERTIFIED track SettleOn's verdict represents: 모니터링 (current, no 졸업요건 term) vs 신규인증 (needs it) | 졸업요건화 여부 flag |
| D5 (#9) | Upload-template change: split 장학금수혜액 into 장학금 vs 실질적 생활비 지원 (and confirm 등록금납입액 excludes 입학금/전형료), vs a documented upload convention | The split amounts |
| D6 (#10) | Scope tuition by `degree_program` for 4YEAR tenants (which values mean 대학원?) — and whether both averages or only the foreign side are scoped | Reliable degree_program data |
| D7 (#7) | Add 초청(sponsorship) tracking: per-year invited count + overstays among invitees | Both counts — **cannot compute today** |
| D8 (#8) | Keep a SettleOn early-warning heuristic at all? If yes: label, banding, and whether it may ever color a *passing* mandatory indicator red | — (policy) |
| D9 (#17) | NULL-차수 completions: require session link (strict) vs keep legacy path with a visible caveat | 차수 linkage in legacy uploads |
| D10 (#12) | Track semesters-completed to honor the 2학기-미만 dropout exclusion (불법체류자 제외 불가) | Semesters-completed per dropout |
| D11 (#14) | Home/illegal-stay demo blocks: wire to live endpoints now vs visibly label as demo until Phase 1-A polish | — (scope) |

**No code has been changed.** Confirm which findings to action and in what grouping (suggested: Stage 1 items #2/#4/#5 + #12 first — they are prerequisites for a meaningful Stage 3 branch).
