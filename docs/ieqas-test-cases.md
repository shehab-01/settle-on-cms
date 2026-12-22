# IEQAS v2.3 test cases (WO §9)

Each test case in the final work order (v2.3 개정 2, §9) is covered by tests named `test_tcNN_*` in `backend/tests/`.
`backend/tests/test_tc_coverage.py` fails when a case has no test, or when this list and the tests differ.

The WO asks for every boundary to be tested at three values (just below, exactly at, just above) and at both
stages. "소명 전" tests reach the value without any 소명 and check that 소명 후 is the same. "소명 후" tests start
below the threshold and reach the value only through the indicator's own 소명 input. Each test reads the threshold
from the seeded rules and checks that it is the WO's number before testing against it.

Run the pure tests with `python -m pytest -m "not db"`. Tests in `*_db.py` files need `IEQAS_TEST_DATABASE_URL`
(see `backend/tests/conftest.py`).

| TC | 대상 | Expected (WO) | Tests | File |
|---|---|---|---|---|
| TC-01 | 등록금 경계 (수도권 4년제) | 79.99 / 80.00 / 80.01 → 미충족 / 충족 / 충족 | `test_tc01_tuition_boundary_capital_univ4_before_claims`, `test_tc01_tuition_boundary_capital_univ4_after_claims` | test_tc_wo.py |
| TC-02 | 등록금 반올림 | 79.995 → 80.00, 충족 | `test_tc02_tuition_ratio_rounds_half_up_at_the_second_decimal` | test_tc_wo.py |
| TC-03 | 등록금 명단 규칙 | 미완납·휴학·환불 제외, 두 학기 등록자 2회 집계 | `test_tc03_tuition_roster_excludes_unpaid_split_leave_and_refund_and_counts_two_semesters_twice` | test_tc_wo.py |
| TC-04 | 법령교육 경계 | 59.99 / 60.00 → 미충족 / 충족; 59분 교육은 산입 제외 | `test_tc04_law_rate_boundary_before_claims`, `test_tc04_law_rate_boundary_after_claims`, `test_tc04_law_session_minutes_boundary` | test_tc_wo.py |
| TC-05 | 법령교육 중복 | 2개 프로그램 이수 → 1명 | `test_tc05_student_with_two_programs_counts_once` | test_tc_wo.py |
| TC-06 | 언어 신입 경계 | 39.99 / 40.00 → 미충족 / 충족 | `test_tc06_lang_new_boundary_before_claims`, `test_tc06_lang_new_boundary_after_claims` | test_tc_wo.py |
| TC-07 | 언어 자체평가 상한 | 추가분 12%p → 신규·모니터링 10%p, 실태조사 5%p | `test_tc07_self_assessment_extra_of_12_points_is_capped`, `test_tc07_self_assessment_cap_boundary`, `test_tc07_cap_applies_to_self_assessment_only` | test_tc_wo.py |
| TC-08 | 중도탈락 규모 경계 (4년제) | 99 / 100 / 499 / 500 / 999 / 1,000명 → 8 / 7 / 7 / 6.5 / 6.5 / 6% | `test_tc08_dropout_size_band_sets_the_threshold` | test_tc_wo.py |
| TC-09 | 중도탈락 산식 | 불법체류자 소명 제외 → 거부, 사유 안내 | `test_tc09_illegal_stayer_cannot_be_taken_off_the_dropouts_by_claim`, `test_tc09_two_semester_completer_code_is_the_one_documented_exception` | test_tc_wo.py |
| TC-10 | 모니터링 종합 | 핵심 4개 중 3개 / 2개 → 충족 / 미충족; 언어는 신입·재학 모두 40% 이상 | `test_tc10_monitoring_needs_three_of_four_core_indicators`, `test_tc10_language_is_met_only_when_new_and_enrolled_are_both_40`, `test_tc10_verdict_uses_the_after_claim_judgment` | test_tc_wo.py |
| TC-11 | 실태조사 종합 | 부실 2개 / 3개 → 대상 아님 / 대상 | `test_tc11_survey_designated_from_three_poor_core_indicators` | test_tc_wo.py |
| TC-12 | 신규 종합 | 기본요건 충족, 한 영역 1/3 → 불합격 후보 | `test_tc12_new_area_that_cannot_reach_two_thirds_is_a_fail_candidate`, `test_tc12_failing_quantitative_indicators_in_different_areas_leave_two_thirds_open` | test_tc_wo.py |
| TC-13 | 대학원대학 | 학위과정 컬럼은 계산에 포함, 일반 대학원 컬럼은 입력 불가 | `test_tc13_degree_columns_of_a_graduate_university_enter_the_calculation`, `test_tc13_general_graduate_files_are_refused_for_a_graduate_university`, `test_tc13_general_graduate_values_cannot_be_typed_in_for_a_graduate_university`, `test_tc13_compare_does_not_hold_the_general_graduate_column_against_a_graduate_university`, `test_tc13_new_student_count_for_the_general_graduate_column_is_not_used` | test_tc_wo_db.py |
| TC-14 | 공시 대조 | 다른 값 → 경고, 소명 사유 입력 후 진행 | `test_tc14_value_different_from_the_disclosure_is_flagged_and_a_reason_lets_it_proceed`, `test_tc14_upload_totals_different_from_the_roster_need_a_reason_to_confirm` | test_tc_wo_db.py |
| TC-15 | 어학연수 키 | course_type = language_program → 사용 불가, 데이터 영향 없음 | `test_tc15_language_program_course_has_no_rules_and_cannot_be_calculated`, `test_tc15_language_program_rules_do_not_change_degree_results`, `test_tc15_language_program_rows_leave_degree_results_unchanged`, `test_tc15_language_program_cannot_be_used_yet` | test_tc_wo.py, test_tc_wo_db.py |
| TC-16 | 다중 테넌트 | 다른 tenant_id로 조회 → 데이터 미노출 | `test_tc16_other_school_sees_none_of_the_data_through_the_services`, `test_tc16_other_school_sees_none_of_the_data_through_the_api` | test_tc_wo_db.py |
| TC-17 | 등록금 환불 제외 | 일부 환불 → 제외, 사유 표시 | `test_tc17_partial_refund_is_excluded_with_its_reason`, `test_tc17_refund_is_waived_by_a_claim_like_the_other_payment_rules` | test_calc_tuition_wo19.py |
| TC-18 | 등록금 복학자 | 기준학기 이전 납부 후 복학 / 이내 납부 → 제외 / 포함 | `test_tc18_returning_student_paid_before_the_semester_is_excluded`, `test_tc18_window_is_per_semester`, `test_tc18_no_return_date_means_no_return_rule` | test_calc_tuition_wo19.py |
| TC-19 | 가로 펼침 변환 | From·To 모두 / 한쪽만 → 2행 / 1행 | `test_tc19_both_semesters_give_two_rows_one_gives_one`, `test_tc19_a_half_filled_semester_is_checked_on_its_own`, `test_tc19_shared_columns_go_to_both_rows_and_per_semester_ones_do_not`, `test_tc19_same_student_and_semester_twice_is_a_duplicate` | test_upload_wide.py |
| TC-20 | 미입력 | 필수 항목 비움 → 지표 판정 확정 불가 | `test_tc20_blank_required_item_makes_tuition_indeterminate`, `test_tc20_verdict_waits_only_when_the_item_could_change_it` | test_missing_wo18.py |
| TC-21 | 열 매핑 재사용 | 같은 형식 재업로드 → 저장된 매핑 자동 적용 | `test_tc21_mapping_fixed_by_hand_is_reused` | test_ieqas_upload_db.py |

## How each case was read

- **Third boundary value.** Where the WO gives two values, the tests add the third: 60.01 and 61분 (TC-04), 40.01
  (TC-06), 101 / 501 / 1,001명 (TC-08), 4 부실 (TC-11), and 79.994 / 79.996 around the 79.995 tie (TC-02).
- **Exact boundaries.** Some ratios need large rosters to land exactly, e.g. 59.99 = 802/1337 and
  39.99 = 535/1338.
- **TC-07.** "12%p" is 12 code-⑤ (자체평가) claims on 100 신입 students. The cap is floor(cap % × (⑨+⑩)) students.
  Other claim codes are not capped.
- **TC-08.** The band follows the school's total foreign students (공시 4-바-2 총계 A). A rate exactly at the
  threshold is 미충족, because the rule is "미만".
- **TC-09.** 소명 codes 2 and 3 cannot take an illegal stayer off the dropouts, and the row says why. Code 1
  (two-semester completer) is the one exception the 01 보고서 (C-1 작성방법 2) allows (decision #25). C-1 values
  typed on the 공시 대조 page replace the 소명자 list, so this check does not run on that path.
- **TC-12.** Qualitative sub-indicators have no input until Phase 1-B and stay open. Today only area C, which has
  two quantitative sub-indicators (중도탈락, 언어), can fall to 1/3 (decision #84).
- **TC-13.** "입력" covers both 공시 4-바-1 paths, file import and typing on screen, plus the 신입 유학생 수
  setting. A 대학원대학 (and a 전문대학) cannot enter the 일반 대학원 column. 공시 대조 leaves that column out,
  and an entered 신입 유학생 수 for it is ignored with a warning.
- **TC-14.** A 공시 mismatch on screen is a warning, not a block. The reason is stored and shown, and the status
  stays "mismatch". Only the upload's 집계 대조 blocks confirming until a reason is given.
- **TC-15.** No CHECK constraint stops `language_program`, but no rules exist for it, so its calculation fails and
  nothing is stored. Rows tagged with it are ignored, and degree results do not change.
