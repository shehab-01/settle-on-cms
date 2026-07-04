# Slice 04 — API layer: illegal-stay risk roster + visa screens

First slice that touches the running server. Wires real, tenant-scoped endpoints
for the screens whose data we can fully back today. `/students` is intentionally
NOT wired yet (its StudentListRow needs risk score / counseling / login history,
which are later slices).

## Files

- `models/domain.py` — adds VisaRecord (OVERWRITE).
- `models/__init__.py` — registers VisaRecord (OVERWRITE).
- `alembic/versions/0003_visa_records.py` — the migration.
- `api/deps.py` — `get_current_tenant_id` (resolves demo tenant 'gangseo'; no
  auth yet — becomes the logged-in user's tenant when OAuth lands).
- `api/schemas.py` — Pydantic response models matching the TS shapes exactly.
- `api/routers/illegal_stay.py` — `GET /illegal-stay/risk`.
- `api/routers/visa.py` — `GET /visa/list`, `GET /visa/expire`.
- `seeds/demo_visa.py` — extra students + visa records across expiry buckets.

## main.py (Claude Code edits this)

Register the two routers, mirroring how the existing test_router is included:

    from api.routers.illegal_stay import router as illegal_stay_router
    from api.routers.visa import router as visa_router
    ...
    app.include_router(illegal_stay_router)
    app.include_router(visa_router)

Routers carry their own prefixes (`/illegal-stay`, `/visa`), so paths are
`/illegal-stay/risk`, `/visa/list`, `/visa/expire` — matching the frontend
contract (root-level, no /api prefix).

## Run order (you, manually)

```
docker compose ... exec backend alembic upgrade head          # creates visa_records
docker compose ... exec backend python seeds/demo_visa.py     # extra students + visas
docker compose ... restart backend                            # picks up new routers
```
(The overlay runs uvicorn --reload, so a restart may be unnecessary, but it's
safe to force one.)

## Validate with curl (no frontend change; USE_MOCK stays true)

```
curl -s http://localhost:3030/illegal-stay/risk | jq
curl -s http://localhost:3030/visa/expire | jq
curl -s http://localhost:3030/visa/list | jq 'length'
```

Expect: /illegal-stay/risk = 5 red (불법체류확정) + several amber (체류만료임박(N일));
/visa/expire = rows within 90 days bucketed red/orange/amber by d-day; /visa/list
= 25 (5 overstayers + 20 extras).

## USE_MOCK flip is deferred

`USE_MOCK` is a single global flag in the frontend, so flipping it routes ALL
endpoints to the backend — including unbuilt ones. We keep it true and validate
via curl. The UI flip is a coordinated step once the illegal-stay + visa screens'
endpoints are all ready.

## Drift check (after upgrade)

```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check4"
```
Bodies must be empty (visa_records has a composite FK — worth confirming). Delete
if empty; paste if not.
