# PROJECT_STATE — warehouse_app

Head: 2026-11-18 — **Bugfixes skip-dry & restyle biru soft** (uncommitted): (1) ROOT FIX `pack_all` (packing.py): saat skip_packing_dry, item Dry di DN di-set `packed_qty = qty` (`_mark_dry_items_packed` via `_dry_item_codes`) di kedua jalur (idempotency & slip baru) — sebelumnya Dry tidak pernah terpack → fully_packed false → status tetap "Belum Dikemas" & tombol submit DN disabled. (2) PackingPanel: klasifikasi Dry/Frozen dipisah dari filter skip (`dryItemsAll`) agar item Dry tidak salah masuk kartu Frozen; tombol kembali → "Kembali ke Picking List". (3) PackingSlipPage: kode `sheetTab`/`defineExpose` nyasar di luar `<script>` (halaman tab Packing error diam-diam — kosong & cetak tak respon) → dipindah ke dalam script. (4) Restyle: SheetCard hijau → **biru soft** (#dcebf7/#9dbdd8), tombol "Cetak Packing List" & tab Frozen kuning → biru soft. Verifikasi: pack_all WFR-2026-00004 → semua packed_qty=qty, tests 145/145 OK, build OK, HTML gabungan endpoint OK. Riwayat: Skip Packing Slip Dry + stepper 3 langkah (draft DN auto-create) tetap uncommitted.

## Status (2026-11-19)

- Reconciled PR #3 with `upstream/main` at `4f20ea3` on `fix/fulfillment-pr3-conflicts`. The original `feat/fulfillment-stage-tabs` branch and PR #3 remain unchanged.
- This branch keeps the stage-tab UI. The earlier stacked one-scroll layout is deferred to a separate change.
- Packing Slip and Manifest reads now check Company/document access. Packing edits use native permissions; lone Stock User Manifest edits remain limited to driver and vehicle fields.
- The replacement branch is local and not pushed. PR #3 remains open because this session cannot close GitHub pull requests.

## Known issues

- Python Stock Reconciliation unit tests could not run because the available test container lacks `production_app/tests/frappe_stub.py`. The SR client Node suite and upstream integration gates passed.
- The upstream W49 POSNext adapter (H3) remains a production deployment blocker.

## Upstream status carried forward (2026-11-06)

- W49 stock-count work has H1, H2, M4, and M5 fixes committed. The POSNext adapter (H3) remains open. Do not deploy that path until the adapter, paired release, cloud check, and backup review are complete.
- Full upstream history remains in merge parent `4f20ea3`, `TASKS.md`, and the linked proof documents.

## Current

- Redesign Packing List editor (DONE, commit 0e9e430):
  - `PackingSlipPage.vue` rewritten: tampilan persis image 2 (Excel), drag baris/kolom/resize manual tanpa dependensi, add-row picker dari DN items, driver + no. mobil di header.
  - Backend: `validate_slip_lines` + `packing_summary` (pure logic, 6 tes baru), save_packing_slip terima driver/vehicle_no + validasi item harus di DN & qty>0, load_packing_slips agregat hasil packing per SO, custom fields via upgrade.py (bench migrate).
  - Rulings tetap: count() v16 error → loop manual; berat per-koli dari baris pertama; prefer DN draft.
- Packing Slip per SO page (DONE, commit e81a4e2 + fix):
  - List per SO (bukan per PS): semua SO dgn DN non-cancelled; status Editable/Read-only/Belum Packing; fallback editor dari DN items bila PS belum ada (klasifikasi frozen/dry via profile).
  - Save: satu PS draft per koli (from_case_no=koli), berat persist via item `net_weight` (header `net_weight_pkg` dihitung ulang ERPNext = sum(net_weight x qty)), berat diambil dari baris pertama koli; kategori persist via `custom_box_size` (K=frozen/B=dry).
  - Rulings: `count()` aggregate get_all v16 error → loop manual; default category = frozen; editor pilih DN draft bila ada beberapa DN per SO.
  - Bug fix (e81a4e2): docstatus 0 falsy `or 2` menyaring DN draft; endpoint save rekursif (alias `_save_packing_slip`); PS wajib >=1 item saat insert.
- W54 Refinements & Print Format Alignment (DONE locally):
  - Stepper Bar Auto-Hide Packing Slip (DONE): Diperbaiki bug di mana stepper bar masih memunculkan step "3. Packing Slip" saat opsi `enable_packing_slip` dimatikan di Pengaturan. Penyebab: `get_profile` pada `profile.py` dan `_profile_payload` pada `loader.py` belum menyertakan kolom `enable_packing_slip`, sehingga saat memuat data preview order nilainya `undefined` (yang secara default dianggap aktif). Kini status `enable_packing_slip` tersinkron penuh dari backend ke frontend, dan tahapan stepper otomatis menciut menjadi 3 langkah bersih (`1. Picking` -> `2. Surat Jalan (DN)` -> `3. Review & Kirim`).
  - Pick List Multi-Page Running Header (DONE): Format cetak Pick List pada halaman ke-2 dst kini tidak lagi mengulang kop surat / letterhead (`.pl-header`) dan rincian customer (`.pl-parties`). Halaman ke-2 dst tampil bersih dengan running header 1 baris ramping (`PICKING LIST — <Doc> [DRY/FROZEN] | Page X / Y`), sehingga tabel item dan blok tanda tangan muat rapi tanpa buang ruang kertas.
  - Fix Multi-Koli Packing Reset & DN Submit Block (DONE): Diperbaiki bug di mana mengemas > 1 koli mereset status kemasan dan gagal submit Delivery Note dengan error `DN_NOT_FULLY_PACKED`. Penyebab: `dn.save()` pada instance `dn` lama di memori menimpa kembali kolom `packed_qty` di database menjadi 0.0. Solusi: update counter kemasan kini menggunakan `frappe.db.set_value` murni tanpa menyentuh tabel anak, ditambah mekanisme auto-sync `packed_qty` dari Packing Slip terbit sebelum validasi submit.
  - Format Print Pick List & Global Letterhead Synced (DONE): Body template Format Print Pick List telah diperbarui mengikuti struktur & CSS yang diberikan (tabel Picker/Packer/Checker, Time, Total Koli, 3 kolom tanda tangan), dengan judul PICKING LIST dan badge DRY/FROZEN (13.5px bold). Letter Head global 'Company Letterhead - Grey' juga telah ditambahkan penanganan khusus Pick List dengan badge DRY/FROZEN di atas judul.
  - Delivery Note Print Format Koli (DONE): Posisi koli pada Letterhead Delivery Note ditukar menjadi `Dry : ______` di kiri lalu `Frozen : ______` di kanan, dengan ukuran font dibesarkan (14px bold, lebar kotak 260px) agar sangat jelas terbaca saat dicetak.
  - Fix Submit Delivery Note Skip Packing Slip (DONE): Pengecekan `DN_NOT_FULLY_PACKED` di `dispatch.py` kini menghormati opsi `enable_packing_slip` dan `require_all_packed`. Jika opsi packing slip dinonaktifkan / dilewati, Delivery Note dapat langsung disubmit tanpa terblokir.
  - Short Pick Instant Modal Popup: Alur picking disederhanakan tanpa birokrasi berbelit. Saat kuantitas barang diambil kurang dari target (stok di gudang kurang), tombol 'Selesaikan Picking' langsung memunculkan pop up rincian barang kurang dan catatan alasan stok kurang, lalu 1-klik konfirmasi langsung menyelesaikan picking dan melompat ke Surat Jalan.
  - Pick List DRY/FROZEN Banner: Ditambahkan badge blok tegas bertuliskan `DRY` atau `FROZEN` di header kanan atas tepat di atas judul `PICKING LIST` pada `Format Print Pick List`, langsung terbaca jelas saat kertas keluar dari printer.
  - Opsi Skip Packing Slip di Settings: Ditambahkan opsi `enable_packing_slip` (Check, default 1) pada `Warehouse Fulfillment Profile` & halaman Settings. Jika dinonaktifkan, tahapan fulfillment menjadi 3 langkah (Picking -> Surat Jalan / DN -> Review & Kirim) dengan tab Packing Slip dilewati dan tombol aksi mengarahkan langsung ke Review & Kirim. Gunicorn container direstart sehingga opsi langsung aktif.
  - Pick List Title & Logo Aspect Ratio: Judul Print Format Pick List diganti menjadi `PICKING LIST`. Logo JURI dibungkus dalam container ber-aspect-ratio alami (`max-width: 105px !important; max-height: 50px !important; object-fit: contain !important;`) sehingga tidak gepeng / terdistorsi oleh CSS tabel bawaan Frappe.
  - Packing Slip Linked to Delivery Note: Format cetak Packing Slip menampilkan `Delivery Note No.` (`doc.delivery_note`), status draf Delivery Note, serta tanggal posting Delivery Note dari tahap draf sebelumnya.
  - Non-Hardcoded Dry Item Exception (Air Mineral Outlet): Ditambahkan konfigurasi pengecualian non-hardcode via field `dry_item_exceptions` pada `Warehouse Fulfillment Profile` dan custom field `custom_fulfillment_category` pada `Item`. Item `PJ260009` (Air Mineral Outlet 600 ml) dalam grup `Produk Jadi Pabrik` kini otomatis terklasifikasi sebagai `dry` tanpa satupun baris hardcode di logika klasifikasi.
  - Fix Packing Slip Frozen Category & Multi-Koli: `against_pick_list` & `item_group` diproyeksikan dari `Delivery Note`, `import json` ditambahkan ke `packing.py`. Pemilihan koli akurat sesuai alokasi.
  - ERPNext Native UI Alignment & Awesomebar: Panel kartu putih bersih standar Desk, label gudang dinamis, dan Awesomebar shortcut registered.
- Backup 29 Okt (DONE): Restored `D:\Backup 29 Okt` (`20261029_134529-stream-database.sql.gz`, 442 real SOs) into `erp.localhost`, extracted public & private files, resolved cloud-only apps in `tabInstalled Application` and global defaults, ran `bench migrate` clean (0 errors), executed `warehouse_app.upgrade.apply()`, and configured `Warehouse Fulfillment Profile` for PT. JUARA ROTI INDONESIA (Frozen: `Produk Jadi Pabrik`). Order queue loads 26 active production SOs (12 Open, 14 Partially Delivered, 385 Completed, 0 Exceptions).
- Docker frappe16 Mount: Permanent bind mount `warehouse-app` in `frappe16/.env` (`COMPOSE_FILE`) so code & built assets never go stale.

## Evidence

- Backend gates green: `w54_schema_gate` (ok: true), `w54_f3_f4_gate` (ok: true, 36 checks), `w49_r0_gate` (ok: true), `w49_f2_gate` (ok: true), `w49_f1_readonly_gate` (ok: true), `w31_gate` (ok: true).
- Unit tests: 98/98 tests PASS in 0.021s.
- `erp.localhost` migration: 0 errors; `get_order_queue` loads 411 production SOs without a single exception.
- Frontend: built cleanly (`npm run build`), served HTTP 200 on port 8080.
- Conflict sync: 163 fulfillment/security unit tests, 1 upgrade regression, 14 frontend tests, 82 SR client tests, Vite build, `bench migrate`, and W54/W49 gates passed on `fulfillment.localhost`.

## Next

1. Review and approve pushing `fix/fulfillment-pr3-conflicts` to the fork. Close PR #3 before opening its replacement.
2. Resolve the W49 POSNext adapter blocker before any production deployment.
3. Run the fulfillment end-to-end flow on the disposable site after the branch review.

## Constraints

- Do not edit core Frappe/ERPNext; do not force native documents through custom fields.
- `fulfillment.localhost` is disposable; `erp.localhost`/`1oktober2026` are not mutation targets.
- Commit locally only; push/merge requires separate authorization.

## Changelog

- 2026-11-19: Reconciled PR #3 with current upstream and added Company/native-permission checks to Packing Slip and Manifest APIs. No push, PR edit, or production deployment was made.
