# ieqas — 2026 IEQAS quantitative-indicator core (degree programs, 3 tracks)

The calculation core for work order v2.3: 등록금 부담률, 법령교육 이수율, 언어능력 (신입·재학), 중도탈락률,
불법체류율, 단순동영상 and the track verdict (신규 / 모니터링 / 실태조사). Each indicator is computed 소명 전 and
소명 후, and the values match the official NRF 02 workbooks to 2 decimal places.

Ported unchanged from settleon-NRF (commit `f9e0440`, 2026-12-21). The only edits are the package name (`app.` →
`ieqas.`), `settings.py` instead of NRF's pydantic config, the database half of `rules/loader.py` removed, and
`uploads/templates.py` split out of NRF's upload service, and `pipeline.py` taken from the pure half of NRF's recalc
service. Decisions behind the rules: `docs/ieqas-decisions.md`.

## Rules for this package

- **Pure.** No imports of the CMS (`api`, `models`, `database`, `config`), SQLAlchemy or FastAPI. Only the standard
  library, `openpyxl` and `yaml`. `tests/test_ieqas_boundary.py` enforces this. The CMS reaches the core through
  adapters that turn its rows into the dataclasses in `calc/types.py` and each module's `*In` types.
- **No threshold literals in `calc/`.** Numbers come from the rule seed (`rules/seed/rule_configs_2026.yaml`) through
  `RuleSet`. `tests/test_no_threshold_literals.py` enforces this (WO-03).
- **Decimal only.** Money is summed in won and truncated to 천원; ratios use ROUND_HALF_UP (`core/decimal_utils.py`).

## Layout

| Path | What |
|---|---|
| `calc/` | One module per indicator plus `verdict.py`; each returns before/after `IndicatorValue`s |
| `pipeline.py` | `TenantData` (a school's inputs) → `calculate` → every indicator + verdict; JSON helpers for the API. The CMS fills `TenantData` in `api/services/ieqas_recalc.py` |
| `rules/engine.py`, `rules/loader.py`, `rules/seed/` | `Rule` / `RuleSet` lookup by indicator, track, school type, course type and year; YAML seeds for the rules and the 02-form cell map |
| `uploads/` | Form specs (1)(2)(4)–(9), header matching, value parsers, blank templates |
| `disclosure/parser.py` | 대학알리미 4-바-1 / 4-바-2 parser |
| `tools/` | Fill a 02 template from results (`form_fill`), read/write workbooks, headless LibreOffice |
| `forms/templates/` | The official 2026 02 workbooks (byte-identical to the NRF application packet) |

## Tests

```bash
cd backend
py -3.11 -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # once (Windows)
.venv/Scripts/python -m pytest -m "not libreoffice"   # ~30 s, no LibreOffice
.venv/Scripts/python -m pytest                        # + parity: fills the 02 templates, recalculates in LibreOffice
```

The parity tests are skipped when `soffice` is not found (set `SOFFICE_PATH` to point at it). The CMS adapter tests
(`-m db`) run only when `IEQAS_TEST_DATABASE_URL` names a Postgres migrated to head (never the `.env` database); each
test runs in a transaction that is rolled back:

```bash
IEQAS_TEST_DATABASE_URL=postgresql://cms:cms@localhost:55432/cms .venv/Scripts/python -m pytest -m db
```
