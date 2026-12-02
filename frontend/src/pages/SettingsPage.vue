<script setup>
// Settings gudang (SPA) — redesign bahasa visual production_workspace:
// .page-head + .panel kaca (.panel-head/.panel-body/.panel-foot) + .form-grid +
// .field + chip native. Logic & data contract tetap dari data/settings.js.
import { ref, computed, onMounted } from 'vue'
import { X } from 'lucide-vue-next'
import { toast } from '@/lib/toast'
import {
	fetchWarehouseOptions,
	fetchHandoverSettings,
	saveHandoverWarehouses,
	fetchGroupItems,
	saveGroupItems,
	fetchProductionBoms,
	saveProductionBoms,
	searchProductionBoms,
	searchItems,
	fetchItemName,
	fetchFulfillmentSettings,
	saveFulfillmentSettings,
	fetchFulfillmentOptions,
} from '@/data/settings'

const warehouses = ref([])
const source = ref('')
const target = ref('')
const groupItems = ref([]) // [{code, name}]
const productionBoms = ref([]) // [{bom, item, item_name}]
const saving = ref(false)
const loading = ref(true)

const itemOptions = ref([])
const pickedItem = ref('')
const input = ref(null) // template ref: kolom Add an item
const bomOptions = ref([])
const pickedBom = ref('')
const bomInput = ref(null)

const ffCompany = ref('')
const ffCompanies = ref([])
const ffProfile = ref(emptyProfile())
const ffLoading = ref(false)
const ffSaving = ref(false)
const ffCanEdit = ref(false)
const ffError = ref('')
const ffLoadedCompany = ref('')
const ffItemGroups = ref([])
const ffLocked = computed(
	() =>
		!ffCanEdit.value ||
		ffLoading.value ||
		!ffCompany.value ||
		ffLoadedCompany.value !== ffCompany.value,
)
let ffLoadToken = 0

function emptyProfile() {
	return {
		name: null,
		company: '',
		enabled: 0,
		config_revision: 0,
		modified: null,
		frozen_item_group: '',
		dry_display_name: 'Dry',
		frozen_display_name: 'Frozen',
		include_child_item_groups: 1,
		dry_parent_warehouse: '',
		frozen_parent_warehouse: '',
		dry_print_format: '',
		frozen_print_format: '',
		print_paper_size: 'A4',
		dry_print_copies: 1,
		frozen_print_copies: 1,
		allow_partial_delivery: 0,
		enable_packing_slip: 1,
		skip_packing_dry: 0,
		short_pick_approval_required: 1,
		require_all_packed: 1,
		require_checker_approval: 1,
		allow_cross_group_packing: 0,
		allow_draft_print: 1,
		barcode_mode_enabled: 0,
		minimum_shelf_life_days: 0,
		role_order_coordinator: '',
		role_picker_dry: '',
		role_picker_frozen: '',
		role_packer: '',
		role_checker: '',
		role_dispatch: '',
	}
}

function normalizeProfile(profile, company) {
	const p = { ...emptyProfile(), ...(profile || {}), company: company || profile?.company || '' }
	if (p.short_pick_approval_required !== undefined) {
		p.short_pick_approval_required = p.short_pick_approval_required ? 1 : 0
	}
	if (p.enable_packing_slip !== undefined) {
		p.enable_packing_slip = p.enable_packing_slip ? 1 : 0
	}
	if (p.skip_packing_dry !== undefined) {
		p.skip_packing_dry = p.skip_packing_dry ? 1 : 0
	}
	return p
}

async function loadFulfillment(company = ffCompany.value) {
	const token = ++ffLoadToken
	// Clear before the request: a failed/slow company switch must never leave the
	// previous company's profile editable or saveable.
	ffLoading.value = true
	ffError.value = ''
	ffCanEdit.value = false
	ffLoadedCompany.value = ''
	ffProfile.value = emptyProfile()
	ffItemGroups.value = []
	try {
		const [settings, options] = await Promise.all([
			fetchFulfillmentSettings(company || undefined),
			fetchFulfillmentOptions(company || undefined),
		])
		if (token !== ffLoadToken) {
			return
		}
		ffCompanies.value = settings.companies || []
		ffCompany.value = settings.company || company || ''
		ffCanEdit.value = Boolean(settings.can_edit)
		ffProfile.value = normalizeProfile(settings.profile, settings.company)
		ffItemGroups.value = options?.item_groups || []
		ffLoadedCompany.value = ffCompany.value
	} catch (e) {
		if (token !== ffLoadToken) {
			return
		}
		ffError.value = e.message
		toast.error(e.message)
	} finally {
		if (token === ffLoadToken) {
			ffLoading.value = false
		}
	}
}

function onFulfillmentCompanyChange() {
	loadFulfillment(ffCompany.value)
}

async function saveFulfillment() {
	if (ffLocked.value || ffSaving.value || !ffProfile.value.frozen_item_group) {
		return
	}
	ffSaving.value = true
	ffError.value = ''
	try {
		const { name, config_revision, modified, ...editable } = ffProfile.value
		const payload = {
			...editable,
			company: ffCompany.value,
			enabled: 1,
			include_child_item_groups: 1,
		}
		if (name && modified) {
			payload.expected_modified = modified
		}
		const result = await saveFulfillmentSettings(payload)
		ffProfile.value = normalizeProfile(result.profile, result.company)
		ffCompany.value = result.company
		ffLoadedCompany.value = result.company
		toast.success('Order Queue classification saved')
	} catch (e) {
		ffError.value = e.message
		toast.error(e.message)
	} finally {
		ffSaving.value = false
	}
}

onMounted(loadFulfillment)

onMounted(async () => {
	try {
		const [opts, settings, grp, pb] = await Promise.all([
			fetchWarehouseOptions(),
			fetchHandoverSettings(),
			fetchGroupItems().catch(() => null),
			fetchProductionBoms().catch(() => null),
		])
		// frappeRequest mengembalikan message endpoint langsung
		warehouses.value = Array.isArray(opts) ? opts : []
		source.value = settings.source || ''
		target.value = settings.target || ''
		if (grp) {
			const names = grp.names || {}
			groupItems.value = (grp.items || []).map((code) => ({
				code,
				name: names[code] || code,
			}))
		}
		if (pb) {
			productionBoms.value = pb.boms || []
		}
	} catch (e) {
		toast.error(e.message)
	} finally {
		loading.value = false
	}
})

const warehouseSelectOptions = computed(() => [
	{ label: '—', value: '' },
	...warehouses.value.map((w) => ({ label: w, value: w })),
])

function removeItem(i) {
	groupItems.value.splice(i, 1)
}

function removeBom(i) {
	productionBoms.value.splice(i, 1)
}

// autocomplete add: query diketik → server-side search; dipilih → fetch nama
// lalu masuk chip (dedup + warning bila sudah ada)
let pickTimer = null
function onItemInput(e) {
	clearTimeout(pickTimer)
	const q = String(e?.target?.value || '').trim()
	pickedItem.value = q
	if (!q) {
		itemOptions.value = []
		return
	}
	pickTimer = setTimeout(async () => {
		try {
			itemOptions.value = await searchItems(q)
		} catch {
			itemOptions.value = []
		}
	}, 250)
}

async function onItemPick(option) {
	const code = option && option.value
	if (!code) {
		return
	}
	input.value = ''
	pickedItem.value = ''
	itemOptions.value = []
	if (groupItems.value.some((it) => it.code === code)) {
		toast.warning('Item already in the list')
		return
	}
	const name = await fetchItemName(code).catch(() => code)
	groupItems.value.push({ code, name })
}

let bomTimer = null
function onBomInput(e) {
	clearTimeout(bomTimer)
	const q = String(e?.target?.value || '').trim()
	pickedBom.value = q
	if (!q) {
		bomOptions.value = []
		return
	}
	bomTimer = setTimeout(async () => {
		try {
			bomOptions.value = await searchProductionBoms(q)
		} catch {
			bomOptions.value = []
		}
	}, 250)
}

function onBomPick(option) {
	const bom = option && option.value
	if (!bom) {
		return
	}
	bomInput.value = ''
	pickedBom.value = ''
	bomOptions.value = []
	if (productionBoms.value.some((it) => it.bom === bom)) {
		toast.warning('BOM already in the list')
		return
	}
	productionBoms.value.push({
		bom,
		item: option.item || '',
		item_name: option.item_name || option.label || bom,
	})
}

async function save() {
	saving.value = true
	try {
		const [rw] = await Promise.all([
			saveHandoverWarehouses(source.value, target.value),
			saveGroupItems(groupItems.value.map((it) => it.code)),
			saveProductionBoms(productionBoms.value.map((it) => it.bom)),
		])
		source.value = rw.source || ''
		target.value = rw.target || ''
		toast.success('Settings saved')
	} catch (e) {
		toast.error(e.message)
	} finally {
		saving.value = false
	}
}
</script>

<template>
	<div class="settings-page">
		<div class="page-head">
			<div class="ph-left">
				<h1>Settings</h1>
			</div>
		</div>

		<section class="panel st-panel">
			<div class="panel-head st-head">
				<h2>Gudang &amp; Produksi</h2>
			</div>
			<div class="panel-body st-body">
				<div class="st-grid">
					<div class="st-col">
						<span class="st-eyebrow">Serah terima</span>
						<div class="field">
							<label for="st-source">Gudang asal</label>
							<select id="st-source" v-model="source" class="select" :disabled="loading">
								<option v-for="o in warehouseSelectOptions" :key="o.value" :value="o.value">{{ o.label }}</option>
							</select>
							<p class="hint">Kosong = otomatis.</p>
						</div>
						<div class="field">
							<label for="st-target">Gudang tujuan <span class="req">*</span></label>
							<select id="st-target" v-model="target" class="select" :disabled="loading">
								<option v-for="o in warehouseSelectOptions" :key="o.value" :value="o.value">{{ o.label }}</option>
							</select>
						</div>
					</div>

					<div class="st-col st-col-group">
						<span class="st-eyebrow">Group request</span>
						<div v-if="groupItems.length" class="st-chips">
							<span
								v-for="(it, i) in groupItems"
								:key="it.code"
								class="chip st-chip"
								:title="it.code"
							>
								<span class="st-chipname">{{ it.name }}</span>
								<button type="button" class="st-chipx" title="Hapus" :aria-label="`Hapus ${it.name}`" @click="removeItem(i)">
									<X :size="13" :stroke-width="2" />
								</button>
							</span>
						</div>
						<p v-else class="hint st-empty">Belum ada item.</p>

						<div class="st-addwrap">
							<input
								ref="input"
								class="input"
								type="text"
								placeholder="Tambah item..."
								:disabled="loading"
								aria-label="Tambah item group request"
								autocomplete="off"
								@input="onItemInput"
								@change="onItemInput"
							/>
							<ul v-if="pickedItem && itemOptions.length" class="st-opts" role="listbox">
								<li v-for="o in itemOptions" :key="o.value">
									<button type="button" role="option" :aria-selected="false" @mousedown.prevent="onItemPick(o)">
										{{ o.label }}
									</button>
								</li>
							</ul>
						</div>
					</div>

					<div class="st-col st-col-production">
						<span class="st-eyebrow">Resep produksi</span>
						<div v-if="productionBoms.length" class="st-chips">
							<span
								v-for="(it, i) in productionBoms"
								:key="it.bom"
								class="chip st-chip"
								:title="it.bom"
							>
								<span class="st-chipname">{{ it.item_name }}</span>
								<button type="button" class="st-chipx" title="Hapus" :aria-label="`Hapus ${it.item_name}`" @click="removeBom(i)">
									<X :size="13" :stroke-width="2" />
								</button>
							</span>
						</div>
						<p v-else class="hint st-empty">Belum ada resep.</p>

						<div class="st-addwrap">
							<input
								ref="bomInput"
								class="input"
								type="text"
								placeholder="Tambah resep..."
								:disabled="loading"
								aria-label="Tambah resep produksi"
								autocomplete="off"
								@input="onBomInput"
								@change="onBomInput"
							/>
							<ul v-if="pickedBom && bomOptions.length" class="st-opts" role="listbox">
								<li v-for="o in bomOptions" :key="o.value">
									<button type="button" role="option" :aria-selected="false" @mousedown.prevent="onBomPick(o)">
										{{ o.label }}
									</button>
								</li>
							</ul>
						</div>
					</div>
				</div>
			</div>
			<div class="panel-foot">
				<span class="spacer" />
				<button class="btn btn-primary" :disabled="saving || loading" @click="save">
					{{ saving ? 'Menyimpan…' : 'Simpan' }}
				</button>
			</div>
		</section>

		<section class="panel ff-panel">
			<div class="panel-head ff-head">
				<div class="ff-panel-title">
					<span class="lead">Order Queue</span>
				</div>
				<div class="ff-status">
					<span v-if="ffProfile.name" class="badge">{{ ffProfile.enabled ? 'Aktif' : 'Nonaktif' }}</span>
					<span v-else class="badge">Baru</span>
					<span v-if="!ffCanEdit" class="ff-readonly-note">Hanya baca</span>
				</div>
			</div>
			<div class="panel-body">
				<div v-if="ffError" class="ff-error" role="alert">{{ ffError }}</div>
				<div v-if="ffLoading" class="hint">Memuat klasifikasi…</div>

				<div class="ff-layout">
					<div class="ff-setup">
						<div v-if="ffCompanies.length > 1" class="ff-company">
							<label for="ff-company">Company</label>
							<select
								id="ff-company"
								v-model="ffCompany"
								class="select"
								:disabled="ffLoading"
								@change="onFulfillmentCompanyChange"
							>
								<option v-for="c in ffCompanies" :key="c.name" :value="c.name">{{ c.name }}</option>
							</select>
						</div>
						<div v-else-if="ffCompany" class="ff-company-label">
							<span>Company</span>
							<strong>{{ ffCompany }}</strong>
						</div>

						<div class="field">
							<label for="ff-frozen-group">Frozen Item Group <span class="req">*</span></label>
							<select
								id="ff-frozen-group"
								v-model="ffProfile.frozen_item_group"
								class="select"
								:disabled="ffLocked"
							>
								<option value="">Pilih Item Group</option>
								<option v-for="group in ffItemGroups" :key="group" :value="group">{{ group }}</option>
							</select>
							<p class="hint">Grup ini Frozen; sisanya Dry.</p>
						</div>
					</div>

					<div class="ff-policies">
						<span class="st-eyebrow">Aturan</span>
						<label class="ff-policy">
							<input
								id="ff-enable-packing-slip"
								v-model="ffProfile.enable_packing_slip"
								type="checkbox"
								:true-value="1"
								:false-value="0"
								:disabled="ffLocked || !ffCanEdit"
							/>
							<span class="ff-policy-text">
								<strong>Packing Slip per koli</strong>
								<small>Nonaktif: langsung ke Surat Jalan.</small>
							</span>
						</label>
						<label class="ff-policy">
							<input
								id="ff-skip-packing-dry"
								v-model="ffProfile.skip_packing_dry"
								type="checkbox"
								:true-value="1"
								:false-value="0"
								:disabled="ffLocked || !ffCanEdit"
							/>
							<span class="ff-policy-text">
								<strong>Lewati Packing Slip Dry</strong>
								<small>Aktif: Dry tanpa Packing Slip.</small>
							</span>
						</label>
						<label class="ff-policy">
							<input
								id="ff-short-pick-approval"
								v-model="ffProfile.short_pick_approval_required"
								type="checkbox"
								:true-value="1"
								:false-value="0"
								:disabled="ffLocked || !ffCanEdit"
							/>
							<span class="ff-policy-text">
								<strong>Short pick perlu approval</strong>
								<small>Aktif: perlu persetujuan; nonaktif: diblokir.</small>
							</span>
						</label>
					</div>
				</div>
			</div>
			<div class="panel-foot">
				<span class="spacer" />
				<button
					v-if="ffCanEdit"
					class="btn btn-primary"
					:disabled="ffLocked || ffSaving || !ffProfile.frozen_item_group"
					@click="saveFulfillment"
				>
					{{ ffSaving ? 'Menyimpan…' : 'Simpan klasifikasi' }}
				</button>
			</div>
		</section>
	</div>
</template>

<style scoped>
.settings-page {
	display: flex;
	flex-direction: column;
	gap: 16px;
	width: 100%;
	max-width: 960px;
	margin: 0 auto;
	padding-bottom: 16px;
}
.settings-page .page-head {
	margin-bottom: 2px;
}
.st-panel,
.ff-panel {
	width: 100%;
	margin: 0;
	background: #fff;
	border-radius: 12px;
	box-shadow: none;
	-webkit-backdrop-filter: none;
	backdrop-filter: none;
}
.st-head {
	padding: 15px 20px;
}
.st-head h2 {
	font-size: 15px;
}
.st-body {
	padding: 18px 20px 20px;
}
.field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.field > label {
	color: var(--ink);
	font-size: 12.5px;
	font-weight: 650;
}
.field .hint {
	margin: 0;
	color: var(--muted);
	font-size: 12.5px;
	line-height: 1.45;
}
.req {
	color: var(--bad-ink);
}
.st-grid {
	display: grid;
	grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
	gap: 22px;
	align-items: start;
}
.st-col {
	display: flex;
	flex-direction: column;
	gap: 10px;
	min-width: 0;
}
.st-col:first-child {
	grid-column: 1 / -1;
	display: grid;
	grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
	gap: 14px 24px;
	padding-bottom: 18px;
	border-bottom: 1px solid var(--line);
}
.st-col:first-child .st-eyebrow {
	grid-column: 1 / -1;
}
.st-col-production {
	border-left: 1px solid var(--line);
	padding-left: 24px;
}
.st-eyebrow {
	color: var(--faint);
	font-size: 10.5px;
	font-weight: 700;
	letter-spacing: 0.09em;
	text-transform: uppercase;
}
.st-empty {
	color: var(--faint) !important;
}
.st-chips {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
	margin: 2px 0 0;
}
.st-chip {
	gap: 8px;
	padding: 5px 6px 5px 11px;
	border-radius: 8px;
	background: #fff;
}
.st-chipname {
	color: var(--ink);
	font-size: 12.5px;
	font-weight: 600;
}
.st-chipx {
	display: grid;
	place-items: center;
	width: 23px;
	height: 23px;
	border: 0;
	border-radius: 50%;
	background: none;
	color: var(--faint);
	cursor: pointer;
}
.st-chipx:hover {
	background: var(--grey-bg);
	color: var(--ink);
}
.st-addwrap {
	position: relative;
	width: 100%;
	margin-top: 2px;
}
.st-opts {
	position: absolute;
	z-index: 20;
	top: calc(100% + 4px);
	left: 0;
	right: 0;
	margin: 0;
	padding: 5px;
	list-style: none;
	border: 1px solid var(--line);
	border-radius: 10px;
	background: #fff;
	box-shadow: 0 12px 32px -12px rgba(36, 48, 58, 0.25);
	max-height: 240px;
	overflow-y: auto;
}
.st-opts button {
	display: block;
	width: 100%;
	padding: 8px 10px;
	border: 0;
	border-radius: 7px;
	background: none;
	font: inherit;
	font-size: 13px;
	color: var(--ink);
	text-align: left;
	cursor: pointer;
}
.st-opts button:hover {
	background: var(--grey-bg);
}
.ff-head {
	align-items: flex-start;
	padding: 15px 20px;
}
.ff-panel-title {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
}
.ff-panel-title .lead {
	color: var(--ink);
	font-size: 15px;
	font-weight: 700;
}
.ff-status {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	flex: none;
}
.ff-readonly-note {
	color: var(--muted);
	font-size: 11px;
}
.ff-layout {
	display: grid;
	grid-template-columns: minmax(0, 360px) minmax(0, 1fr);
	gap: 24px;
	align-items: start;
}
.ff-setup {
	display: flex;
	flex-direction: column;
	gap: 14px;
	min-width: 0;
	max-width: 360px;
}
.ff-company {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 6px;
}
.ff-company label {
	font-size: 12.5px;
	font-weight: 650;
}
.ff-company .select {
	width: 100%;
	min-width: 0;
}
.ff-company-label {
	display: flex;
	align-items: baseline;
	gap: 8px;
	color: var(--muted);
	font-size: 12px;
}
.ff-company-label strong {
	color: var(--ink);
	font-size: 13px;
}
.ff-policies {
	display: flex;
	flex-direction: column;
	min-width: 0;
	border-left: 1px solid var(--line);
	padding-left: 24px;
}
.ff-policies > .st-eyebrow {
	margin-bottom: 3px;
}
.ff-policy {
	display: grid;
	grid-template-columns: 16px minmax(0, 1fr);
	gap: 10px;
	padding: 10px 0;
	border-top: 1px solid var(--line);
	cursor: pointer;
}
.ff-policy:first-of-type {
	border-top: 0;
	padding-top: 8px;
}
.ff-policy input {
	width: 15px;
	height: 15px;
	margin: 2px 0 0;
	accent-color: var(--brand);
}
.ff-policy:has(input:disabled) {
	cursor: not-allowed;
}
.ff-policy:has(input:disabled) .ff-policy-text {
	opacity: 0.6;
}
.ff-policy-text {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.ff-policy-text strong {
	color: var(--ink);
	font-size: 12.5px;
	font-weight: 600;
}
.ff-policy-text small {
	color: var(--muted);
	font-size: 11.5px;
	line-height: 1.4;
}
.ff-error {
	margin-bottom: 14px;
	padding: 10px 12px;
	border: 1px solid #f0c7c0;
	border-radius: 8px;
	background: #fff6f4;
	color: #9b2c1f;
	font-size: 12px;
}
@media (max-width: 900px) {
	.st-grid {
		grid-template-columns: 1fr;
	}
	.st-col:first-child {
		grid-column: auto;
		grid-template-columns: 1fr;
	}
	.st-col-production {
		grid-column: auto;
		border-top: 1px solid var(--line);
		border-left: 0;
		padding-top: 20px;
		padding-left: 0;
	}
	.ff-layout {
		grid-template-columns: 1fr;
	}
	.ff-setup {
		max-width: none;
	}
	.ff-policies {
		border-top: 1px solid var(--line);
		border-left: 0;
		padding-top: 16px;
		padding-left: 0;
	}
}
@media (max-width: 760px) {
	.st-head,
	.ff-head {
		padding: 14px 16px;
	}
	.st-body {
		padding: 14px 16px 16px;
	}
	.panel-foot {
		padding-left: 16px;
		padding-right: 16px;
	}
	.ff-company {
		align-items: flex-start;
		flex-direction: column;
		gap: 4px;
	}
	.ff-company .select {
		width: 100%;
	}
	.ff-status {
		width: 100%;
		justify-content: flex-start;
	}
	.panel-foot .btn {
		width: 100%;
	}
}
</style>
