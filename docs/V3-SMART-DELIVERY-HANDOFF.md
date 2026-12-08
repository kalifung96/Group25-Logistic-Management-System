# Group 25: v3 AI Transport Handoff and Completion Evidence

**Release date:** 12 November 2026  
**Audience:** HKMU COMP3500SEF Group 25 / Project Review team  
**Version:** `3.0-ai-transport`

## Decision

The groupmate asked whether the key **AI transportation** functionality was still present. The shared v2 source had a functional end-to-end logistics prototype but only a fixed 24-hour illustrative ETA. **v3 preserves the v2 logistics workflow and adds back an actual trained ML duration predictor plus a limited multi-stop route-sequencing demo.** Nothing here implies real-time GPS, traffic-aware maps, production-ready security or a real-world-validated forecast.

## Change summary (v2 → v3)

| ID | Work item | Actual state | Evidence |
|---|---|---|---|
| C-01 | Preserve login, customer ordering, stock reservation, cancellation, dispatch, tracking, exceptions, completion, RBAC | Retained | `tests/test_system.py`, 28 existing tests |
| C-02 | Restore Gradient Boosting delivery duration prediction after first `in_transit` | Implemented | `ai_module/`; `POST /api/ai/estimate`; tests 34–38 |
| C-03 | Allow dispatch features to be recorded with shipment | Implemented for new shipments | `distance_km`, `weight_kg`, `service_type` in schema; test 33 |
| C-04 | Add approximate multi-stop routing suggestion for same courier | Implemented as zone-centroid *heuristic demo* | `POST /api/routes/optimize`; tests 29–32, 40 |
| C-05 | Add role privacy to ETA, and allow AI failure without blocking core workflow | Implemented | tests 36–37 |
| C-06 | Preserve existing v2 DB records during column migration | Implemented and covered by a migration test | test 39; backup required before copying real demo DB |
| C-07 | Show AI and route outputs through shared browser interface | Interface elements present | `index.html`; manual v3 browser validation still required |
| C-08 | Re-run automated services and real HTTP | Verified on 12 Nov 2026 | `40/40` unit/service cases and `20/20` HTTP calls |
| C-09 | Re-run model-vs-baseline evaluation | Verified | 4,000 synthetic rows; 800 held-out; MAE `0.754` vs `0.169` h (77.6% relative lower MAE) |

**Test interpretation:** `40` means Python test cases, and `20` means HTTP requests through a test script. They are different test levels and **must not** be claimed as 60 independent requirement acceptance scenarios. Earlier 30/30 and 50/50 reports relate to a **different prior project implementation**, not the current v3 test suite.

## Requirements → implementation → test mapping

| FR | Testable requirement | API / UI | Main verification |
|---|---|---|---|
| FR-01 | Valid demo login, expired/revoked token rejected | login/logout | tests 01, 02, 19, 20 |
| FR-02 | Order with stock allocation, invalid stock rolls back | orders | tests 03–05, 21–22, 27–28 |
| FR-03 | Customer and courier data isolation | dashboard | tests 06, 11, 36 |
| FR-04 | Cancel only prior to dispatch; stock restored once | cancel | tests 08–09, 26 |
| FR-05 | Dispatcher assigns valid courier and required AI inputs; one shipment/order | shipments | tests 07, 10, 23, 33 |
| FR-06 | Valid sequential courier transitions only | tracking | tests 11–12, 16 |
| FR-07 | Exception → recover → deliver with event history | tracking | tests 14 + HTTP flow |
| FR-08 | Delivery requires recipient acknowledgement; order completed atomically | tracking | tests 13, 15–16 + HTTP flow |
| FR-09 | Stock receives and movement audit; dispatcher only | stock/dashboard | tests 17–18, 24 |
| FR-10 | On-demand synthetic ML duration estimate, only after dispatch, authorized user, safe degradation | ai/estimate | tests 34–38 + HTTP |
| FR-11 | Dispatcher-only suggested stop sequence for 2–20 assigned active shipments, no worse than baseline | routes/optimize | tests 29–32, 40 + HTTP |
| FR-12 | v2 demo DB migration preserves existing orders and initializes new fields | start/seed | test 39 |

See `docs/traceability-v3.csv` for exact requirement entries. Note: current `docs/use-case.puml`, `docs/sequence.puml`, `docs/architecture.puml` and `docs/erd.puml` derive from v2 and require v3 revision before being submitted as updated diagrams.

## Review demo checklist

1. Start `python3 app.py --port 8000` after `pip install -r requirements-ai.txt`.
2. Sign in `alice` and create **two or more** fictional orders in different `delivery_zone` values. Use stock quantity ≤ available.
3. Sign in `dispatch` and assign both orders to `courier` with valid distance, weight and Standard/Express service.
4. Demonstrate the **Smart Delivery Route Planning** panel (dispatcher): choose courier and Kowloon Bay origin. Capture suggested stop order and comparison; explain simulated zone-centroid distances and no navigation changes.
5. Sign in `courier` and mark one shipment `in_transit`; show order history with event trace.
6. Sign in `alice` and press **View AI delivery estimate** for that shipment. Capture predicted total duration, UTC arrival estimate and synthetic-data disclaimer.
7. Sign in `courier` and exercise exception → recovery → delivered with fictional recipient acknowledgement. Sign in `alice` again to show order completed; optionally show that no active prediction appears after delivery.
8. Test denied access using `bob` or `courier2`; ensure no unauthorized data is visible. Show stock ledger and cancellation on a separate placed order.
9. Execute `python3 verify.py` and capture actual test evidence. Include model evaluation method/data split in speaker notes.

### Suggested slide wording

**Implemented:** 'An integrated customer-to-delivery logistics flow, with server-enforced demo roles, stock allocation, exception handling and audit history. An optional Gradient Boosting model predicts delivery duration after dispatch; an illustrative route-ordering algorithm compares suggested stop sequences for the same courier.'

**Validated:** 'On the current v3 codebase, 40 isolated Python tests and 20 HTTP smoke checks passed. Model MAE was 0.169 h versus a 0.754 h training-median baseline on 800 held-out synthetic examples (77.6% lower).'

**Still pending:** 'Real-world ETA data, live road routing/GPS, full browser accessibility/usability evidence, signed JWT or production security, and updated UML/ERD diagrams reflecting v3.'

## Current boundaries and remaining work

- **Not a new deployable cloud service:** local-only Python HTTP server with SQLite. No HTTPS or verified deployment guide for a public environment.
- **Authentication:** expiring opaque sessions with PBKDF2 demo credentials, **not JWT**.
- **ETA:** trained on generated data, not real delivery records; total duration from first in-transit event, **not live remaining time**. App keeps a separate legacy `shipments.eta` 24-hour placeholder for compatibility; do not mix that field with the ML result.
- **Route:** Haversine distance between coarse Hong Kong demo-zone centroids; no routing by actual street, driving distance, time windows, live traffic, vehicle constraints or guarantee of global optimum. Route suggestions do not update assignments.
- **Testing:** 40/40 Python and 20/20 HTTP checks passed in this environment. Full browser automation was **not** completed here because Chromium navigation to local pages was blocked by the execution environment; a real Chrome/Edge manual demo should be recorded on the team's laptop.
- **Documentation:** old v2 master plan/diagrams are an archived design baseline; amend before official presentation.
- **Priority next:** refresh Use Case / Sequence / ERD / traceability, run real UI rehearsal, add automated front-end E2E tests if possible, secure demo credentials, and preserve screenshot + log evidence.

## How to reproduce without modifying existing demo data

```bash
python3 -m pip install -r requirements-ai.txt
python3 verify.py
python3 -m ai_module.evaluate_model
```

`verify.py` starts a private temporary server and SQLite database. Run the actual browser app separately with `python3 app.py --port 8000`. Keep real shipping/customer data out of this coursework demo.
