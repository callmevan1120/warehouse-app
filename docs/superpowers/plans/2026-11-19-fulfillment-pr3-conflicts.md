# Fulfillment PR #3 Conflict Resolution Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task by task. Steps use checkbox syntax for tracking.

**Goal:** Make a replacement fulfillment branch mergeable with the latest Muhayus `main` without losing behavior from either branch.

**Architecture:** Start from the PR #3 head on `fix/fulfillment-pr3-conflicts` and merge `upstream/main` without rewriting history. Resolve source conflicts by comparing the merge base and both branch versions. Rebuild generated frontend assets from the resolved source.

**Tech Stack:** Git, Python 3.14, Frappe/ERPNext v16, Vue 3, Vite.

**Spec:** `docs/superpowers/specs/2026-11-19-fulfillment-pr3-sync-design.md`

## Global Constraints

- Keep `feat/fulfillment-stage-tabs` and PR #3 unchanged.
- Do not merge into Muhayus `main` or deploy to production.
- Run integration gates only on the disposable `fulfillment.localhost` site.
- Keep schema setup idempotent and preserve role checks.
- Build frontend assets from source with `npm run build`; do not hand-merge hashed bundles.
- Do not add dependencies.

## Review Focus

- Skip-dry packing must mark dry rows packed in both new-slip and idempotent paths; check `test_fulfillment_packing.py`.
- An empty Delivery Note must remain blocked when skip-dry is enabled; check `test_fulfillment_dispatch.py`.
- Dry exceptions must not move dry items into the frozen panel; check fulfillment classification and frontend build.
- Disabling packing slips must not block DN submit; check `w54_f3_f4_gate`.
- Repeated migration must not duplicate fields or workspaces; check `w54_schema_gate` after `bench migrate`.
- Upstream stock-count client protections must remain intact; run the Node suite in `sr_client_script.test.mjs`.
- Warehouse queue reads must stay limited to readable companies even when a role-gated lookup uses `get_all`; check `w49_f1_readonly_gate`.
- Upgrade must retire legacy Stock Reconciliation scripts once; check `test_upgrade_client_scripts.py`.
- Inventory must keep the upstream company filter and company-scoped warehouse options; check `inventory-regression.test.mjs`.
- Packing Slip reads must enforce Company/Sales Order access, and edits must use write roles and native DocType permissions; check `test_fulfillment_packing_security.py`.
- Workspace profile responses may add settings, but must retain the required print-format fields; check `w54_f3_f4_gate`.
- Built asset references must match files in `warehouse_app/public/gudang`; check the build output and `index.html`.

---

### Task 1: Merge upstream and reconcile project state

**Files:**
- Modify: `PROJECT_STATE.md`
- Modify: `TASKS.md` if the merge reports a conflict

- [ ] Confirm the branch is `fix/fulfillment-pr3-conflicts` with no tracked changes. Keep the plan artifact and verify no incoming path collides with it.
- [ ] Merge `upstream/main` without committing the merge.
- [ ] Resolve state files without dropping active work or history from either side.
- [ ] Check `git status` and `git diff --check`.

### Task 2: Reconcile backend fulfillment and schema

**Files:**
- Modify: `warehouse_app/upgrade.py`
- Modify: `warehouse_app/warehouse_app/doctype/warehouse_fulfillment_profile/warehouse_fulfillment_profile.json`
- Modify: `warehouse_app/warehouse_app/fulfillment/{api,dispatch,generation,loader,packing,permissions,profile,settings_api,workspace}.py`
- Modify: `warehouse_app/tests/test_fulfillment_dispatch.py`
- Create: `warehouse_app/tests/test_upgrade_client_scripts.py`

- [ ] Compare each conflicted function with the merge base, upstream, and PR versions.
- [ ] Keep upstream behavior outside fulfillment and preserve requested fulfillment rules.
- [ ] Keep permission checks and idempotent schema changes intact.
- [ ] Run fulfillment unit tests in `frappe16-backend-1`:

```text
docker exec frappe16-backend-1 bash -c "cd /home/frappe/frappe-bench/apps/warehouse_app && /home/frappe/frappe-bench/env/bin/python -m unittest discover -s warehouse_app/tests -p 'test_fulfillment_*.py' -t ."
```

- [ ] Run the upgrade regression test:

```text
docker exec frappe16-backend-1 bash -c "cd /home/frappe/frappe-bench/apps/warehouse_app && /home/frappe/frappe-bench/env/bin/python -m unittest warehouse_app.tests.test_upgrade_client_scripts -v"
```

- [ ] Run the upstream stock-count client tests from the repository root:

```text
$env:SR_SCRIPT = (Resolve-Path 'warehouse_app/public/js/stock_reconciliation.js').Path
$env:NATIVE_SR_SCRIPT = (Resolve-Path 'warehouse_app/tests/fixtures/native_stock_reconciliation.js').Path
node --test warehouse_app/tests/sr_client_script.test.mjs
```

The Python stock-count unit tests require `production_app/tests/frappe_stub.py`, which is absent from the available container and workspace. Do not create a replacement stub for this merge.

### Task 3: Reconcile frontend source

**Files:**
- Modify: `frontend/src/components/fulfillment/PackingPanel.vue`
- Modify: `frontend/src/data/fulfillment.js`
- Modify: `frontend/src/pages/{FulfillmentPage,FulfillmentWorkspacePage,InventoryPage,SettingsPage}.vue`
- Modify: `frontend/src/router.js`
- Modify: other frontend conflict files reported by Git

- [ ] Preserve the current stage-tab fulfillment flow and upstream route behavior.
- [ ] Preserve settings behavior and the skip-dry classification split.
- [ ] Run `node --test frontend/tests/*.mjs` from the repository root.
- [ ] Run `npm run build` from `frontend/`.

### Task 4: Rebuild assets and run integration gates

**Files:**
- Regenerate: `warehouse_app/public/gudang/`
- Regenerate: `warehouse_app/www/gudang.html`

- [ ] Run `bench migrate` only on `fulfillment.localhost`.
- [ ] Run `warehouse_app.tests.w54_schema_gate.run_gate` on `fulfillment.localhost`.
- [ ] Run `warehouse_app.tests.w54_f3_f4_gate.run_gate` on `fulfillment.localhost`.
- [ ] Run `warehouse_app.tests.w49_f1_readonly_gate.run_gate` on `fulfillment.localhost`.
- [ ] Confirm generated asset references resolve and `git diff --check` passes for code and generated assets. Keep upstream Markdown hard-break spaces unchanged.
- [ ] Review the complete diff against `upstream/main` for unintended deletions or unrelated changes.
- [ ] After checks pass, get approval for the merge commit message and finalize the merge commit.
- [ ] Stop before push or PR creation until the user reviews the verified branch.

### Final review fix: Packing Slip access

**Files:**
- Modify: `warehouse_app/warehouse_app/fulfillment/permissions.py`
- Modify: `warehouse_app/warehouse_app/fulfillment/api.py`
- Modify: `warehouse_app/warehouse_app/fulfillment/packing_slip_page.py`
- Modify: `warehouse_app/warehouse_app/doctype/delivery_manifest/delivery_manifest.py`
- Create: `warehouse_app/tests/test_fulfillment_packing_security.py`
- Create: `warehouse_app/tests/test_fulfillment_manifest_security.py`

- [ ] Add failing tests for unreadable Company/Sales Order/Delivery Note, Stock User-only packing writes, native DocType writes, and Manifest company scope.
- [ ] Enforce Company and document read permissions before Packing Slip and Manifest queries.
- [ ] Require the existing write-role gate and native DocType permissions for Packing Slip writes. Keep the explicit Stock User driver-only Manifest path.
- [ ] Run the security tests, fulfillment tests, and W54/W49 gates on `fulfillment.localhost`.
