"""정량지표 보고서 (work order v1.1, WO-21~30): the 모니터링 and 실태조사 reports as 재단's Word samples show them.

format.yaml               the common 규격: page, fonts, sizes, lines, colours (WO-22)
cover.yaml                표지 (WO-23)
monitoring.yaml, survey.yaml   목차 and 본문 of a track: texts, tables, cell widths and merges (WO-24, 25)
template.py               reads those files into plain paragraphs and tables
content.py                puts the values, the rules' texts and the 소명 sentences in (WO-26, 27)

Nothing is calculated here: the numbers are those of the indicator screens. ``api/services/report_docx.py`` writes the
result as .docx.
"""
