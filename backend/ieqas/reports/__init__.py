"""정량지표 보고서 (work order v1.1, WO-21~30): the 모니터링 and 실태조사 reports as .hwpx.

monitoring.hwpx, survey.hwpx   재단's own forms of 2026 (서식3, 서식5), with ``${names}`` where the report has values. To
                               change one, or to prepare the next year's, open it in 한글, type the names and save as
                               .hwpx. ``content.Report.field`` knows the names; the report's body begins on the page
                               where the page number starts again.
settings.yaml                  what the names stand for, the file name and the 초안 mark
content.py                     the values, the rules' texts and the 소명 sentences (WO-26, 27)

Nothing is calculated here: the numbers are those of the indicator screens. ``api/services/report_hwpx.py`` writes the
file.
"""
