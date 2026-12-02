<script setup>
// Production gudang: pilih BOM gudang -> qty -> Work Order + Manufacture
// Stock Entry langsung submit. Bahan berkurang dan output bertambah saat itu.
// Hanya dua gudang yang boleh dipilih (Bahan Baku / Barang Jadi), mengikuti
// setting Manufacturing Settings yang sama dengan alur serah terima.
import { computed, onMounted, ref } from 'vue'
import { CheckCircle2, PackagePlus, Search, SearchX } from 'lucide-vue-next'
import { createWorkOrder, fetchProductionContext } from '@/data/production'
import { fmtDate, fmtNum } from '@/lib/format'
import { toast } from '@/lib/toast'

const loading = ref(false)
const creating = ref('')
const search = ref('')
const warehouse = ref('')
const context = ref(null)
const qty = ref({})
const lastCreated = ref(null)
const tab = ref('produce') // produce | history

const warehouses = computed(() => context.value?.warehouses || [])
const boms = computed(() => context.value?.boms || [])
const recent = computed(() => context.value?.recent_work_orders || [])
const selectedWarehouse = computed(
	() => warehouses.value.find((row) => row.name === warehouse.value) || null,
)
const filteredBoms = computed(() => {
	const term = search.value.trim().toLowerCase()
	if (!term) return boms.value
	return boms.value.filter(
		(bom) =>
			bom.name.toLowerCase().includes(term) ||
			bom.production_item.toLowerCase().includes(term) ||
			bom.item_name.toLowerCase().includes(term),
	)
})

function estimatedQty(bom) {
	const limits = (bom.materials || [])
		.filter((material) => Number(material.qty) > 0)
		.map((material) => Number(material.available_qty || 0) / Number(material.qty))
	if (!limits.length) return 0
	return Math.max(0, Math.floor(Math.min(...limits) * Number(bom.display_quantity || 0)))
}

async function load(selected = warehouse.value) {
	loading.value = true
	try {
		const data = await fetchProductionContext(selected)
		context.value = data
		warehouse.value = data.selected_warehouse
		const nextQty = {}
		for (const bom of data.boms || []) {
			nextQty[bom.name] = bom.display_quantity || 1
		}
		qty.value = nextQty
		if ((data.boms || []).length <= 1) search.value = ''
	} catch (error) {
		toast.error(error.message)
	} finally {
		loading.value = false
	}
}

async function selectWarehouse(name) {
	if (name === warehouse.value || loading.value) return
	await load(name)
}

async function submit(bom) {
	const amount = Number(qty.value[bom.name])
	if (!(amount > 0)) {
		toast.error('Jumlah harus lebih dari 0')
		return
	}
	creating.value = bom.name
	try {
		const result = await createWorkOrder({
			bom: bom.name,
			qty: amount,
			warehouse: warehouse.value,
			uom: bom.display_uom,
		})
		lastCreated.value = result
		toast.success(
			`${result.item_name}: ${fmtNum(result.display_qty)} ${result.display_uom} selesai`,
		)
		await load(warehouse.value)
	} catch (error) {
		toast.error(error.message)
	} finally {
		creating.value = ''
	}
}

onMounted(() => load())
</script>

<template>
	<div class="production">
		<div class="page-head prod-head">
			<div class="ph-left">
				<h1>Production</h1>
				<p class="sub">Pilih resep, isi jumlah, lalu produksi.</p>
			</div>
			<div class="wh-picker">
				<span class="wh-label">Gudang</span>
				<div class="wh-switch" role="tablist" aria-label="Working warehouse">
					<button
						v-for="row in warehouses"
						:key="row.name"
						type="button"
						role="tab"
						class="wh-tab"
						:class="{ on: warehouse === row.name }"
						:aria-selected="warehouse === row.name"
						:title="row.name"
						@click="selectWarehouse(row.name)"
					>
						{{ row.label }}
					</button>
				</div>
			</div>
		</div>

		<div class="prod-tabs" role="tablist" aria-label="Production views">
			<button
				id="prod-tab-produce"
				type="button"
				role="tab"
				class="prod-tab"
				:class="{ on: tab === 'produce' }"
				:aria-selected="tab === 'produce'"
				aria-controls="prod-view-produce"
				@click="tab = 'produce'"
			>
				Produksi
			</button>
			<button
				id="prod-tab-history"
				type="button"
				role="tab"
				class="prod-tab"
				:class="{ on: tab === 'history' }"
				:aria-selected="tab === 'history'"
				aria-controls="prod-view-history"
				@click="tab = 'history'"
			>
				Riwayat Produksi
				<span v-if="recent.length" class="prod-tabcount">{{ recent.length }}</span>
			</button>
		</div>

		<section
			v-if="tab === 'produce'"
			id="prod-view-produce"
			class="prod-panel"
			role="tabpanel"
			aria-labelledby="prod-tab-produce"
		>
			<div v-if="boms.length > 1" class="panel-head prod-head-bar">
				<h2>Resep</h2>
				<div class="searchbox">
					<Search :size="15" :stroke-width="2" class="search-ico" />
					<input
						v-model="search"
						class="input"
						type="search"
						placeholder="Cari resep atau item"
						aria-label="Cari resep atau item"
					/>
				</div>
			</div>

			<div v-if="lastCreated" class="created-strip" role="status">
				<CheckCircle2 :size="17" :stroke-width="2" />
				<span>
					<strong>{{ fmtNum(lastCreated.display_qty) }} {{ lastCreated.display_uom }}</strong>
					{{ lastCreated.item_name }} selesai. Hasil masuk ke
					{{ lastCreated.fg_warehouse }}.
				</span>
			</div>

			<div v-if="loading" class="empty-inset">
				<p class="etitle">Memuat resep…</p>
			</div>
			<div v-else-if="!boms.length" class="empty-inset">
				<span class="eico"><SearchX :size="19" :stroke-width="1.8" /></span>
				<p class="etitle">Belum ada resep produksi</p>
				<p class="ehint">
					Pilih BOM yang boleh diproduksi di
					<a class="rowlink" href="/gudang/settings">Settings</a>.
				</p>
			</div>
			<div v-else-if="!filteredBoms.length" class="empty-inset">
				<span class="eico"><SearchX :size="19" :stroke-width="1.8" /></span>
				<p class="etitle">Resep tidak ditemukan</p>
				<p class="ehint">Coba nama item atau kode BOM lain.</p>
			</div>
			<div v-else class="recipe-grid">
				<article v-for="bom in filteredBoms" :key="bom.name" class="recipe-card">
					<div class="recipe-title">
						<h2>{{ bom.item_name }}</h2>
					</div>
					<p class="recipe-estimate" :class="{ short: !bom.can_make }">
						<span>Estimasi</span>
						<strong>{{ fmtNum(estimatedQty(bom)) }} {{ bom.display_uom }}</strong>
					</p>

					<div class="recipe-action">
						<label class="qty-field">
							<input
								v-model="qty[bom.name]"
								class="input"
								type="number"
								min="0"
								step="any"
								:aria-label="`Jumlah ${bom.display_uom} untuk ${bom.item_name}`"
							/>
							<span class="qty-unit">{{ bom.display_uom }}</span>
						</label>
						<button
							type="button"
							class="btn btn-primary recipe-btn"
							:disabled="creating === bom.name"
							@click="submit(bom)"
						>
							<PackagePlus :size="15" :stroke-width="2" />
							{{ creating === bom.name ? 'Memproses…' : 'Buat' }}
						</button>
					</div>
				</article>
			</div>
		</section>

		<section
			v-else
			id="prod-view-history"
			class="panel recent-card"
			role="tabpanel"
			aria-labelledby="prod-tab-history"
		>
			<div class="panel-head recent-head">
				<div class="recent-title">
					<h2>Riwayat Produksi</h2>
				</div>
				<span class="recent-wh">{{ selectedWarehouse?.name || '' }}</span>
			</div>
			<div v-if="!recent.length" class="empty-inset recent-empty">
				<p class="etitle">Belum ada hasil produksi</p>
				<p class="ehint">Hasil produksi yang selesai akan muncul di sini.</p>
			</div>
			<div v-else class="res-table">
				<div class="res-thead">
					<span>Produk</span>
					<span class="th-kanan">Hasil</span>
					<span class="th-kanan">Waktu</span>
				</div>
				<div v-for="row in recent" :key="row.name" class="res-row">
					<span class="wo-prod">{{ row.item_name }}</span>
					<span class="res-qty">
						<strong>{{ fmtNum(row.display_qty) }} {{ row.display_uom }}</strong>
					</span>
					<span class="res-time">{{ fmtDate(row.creation) }}</span>
				</div>
			</div>
		</section>
	</div>
</template>

<style scoped>
.production {
	display: flex;
	flex-direction: column;
	gap: 16px;
	width: 100%;
	max-width: 1120px;
	margin: 0 auto;
	padding-bottom: 16px;
}
.prod-head {
	align-items: flex-end;
	margin-bottom: 2px;
}
.prod-tabs {
	display: flex;
	align-items: center;
	gap: 4px;
	border-bottom: 1px solid var(--line);
}
.prod-tab {
	position: relative;
	display: inline-flex;
	align-items: center;
	gap: 7px;
	margin-bottom: -1px;
	padding: 8px 12px 11px;
	border: 0;
	border-bottom: 2px solid transparent;
	background: none;
	color: var(--muted);
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	cursor: pointer;
}
.prod-tab:hover {
	color: var(--brand-strong);
}
.prod-tab.on {
	border-bottom-color: var(--brand);
	color: var(--brand-strong);
}
.prod-tab:focus-visible {
	outline: 2px solid #93c5fd;
	outline-offset: 1px;
	border-radius: 4px;
}
.prod-tabcount {
	display: grid;
	place-items: center;
	min-width: 19px;
	height: 19px;
	padding: 0 5px;
	border-radius: 10px;
	background: var(--brand-soft);
	color: var(--brand-strong);
	font-size: 10.5px;
	font-weight: 700;
	line-height: 1;
}
.wh-picker {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 5px;
	flex: none;
}
.wh-label {
	color: var(--faint);
	font-size: 10.5px;
	font-weight: 700;
	letter-spacing: 0.07em;
	text-transform: uppercase;
}
.wh-switch {
	display: inline-flex;
	gap: 2px;
	padding: 3px;
	border-radius: 9px;
	background: var(--grey-bg);
}
.wh-tab {
	border: 0;
	border-radius: 6px;
	background: transparent;
	padding: 6px 14px;
	color: var(--muted);
	font: inherit;
	font-size: 12.5px;
	font-weight: 600;
	cursor: pointer;
}
.wh-tab.on {
	background: #fff;
	color: var(--ink);
	box-shadow: 0 1px 2px rgba(36, 48, 58, 0.1);
}
.wh-tab:focus-visible {
	outline: 2px solid #93c5fd;
	outline-offset: 1px;
}
.prod-panel {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.recent-card {
	background: #fff;
}
.prod-head-bar {
	justify-content: space-between;
	gap: 16px;
	padding: 0;
	border: 0;
	background: transparent;
}
.prod-head-bar h2,
.recent-title h2 {
	font-size: 15px;
}
.prod-head-bar .searchbox {
	width: 320px;
	flex: none;
}
.prod-head-bar .searchbox .input {
	width: 100%;
	height: 34px;
	padding-left: 33px;
}
.created-strip {
	display: flex;
	align-items: center;
	gap: 9px;
	margin: 0;
	padding: 11px 13px;
	border-radius: 8px;
	background: var(--ok-soft);
	color: var(--ok-strong);
	font-size: 13px;
	line-height: 1.4;
}
.created-strip svg {
	flex: none;
}
.created-strip strong {
	font-weight: 700;
}
.recipe-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
	gap: 16px;
}
.recipe-card {
	display: flex;
	flex-direction: column;
	padding: 20px 18px;
	border: 1px solid var(--line);
	border-radius: 14px;
	background: #fff;
}
.recipe-title {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}
.recipe-title h2 {
	font-size: 16px;
	line-height: 1.35;
}
.recipe-estimate {
	display: flex;
	align-items: baseline;
	gap: 6px;
	margin-top: 8px;
	margin-bottom: 18px;
	color: var(--muted);
	font-size: 12.5px;
	line-height: 1.5;
}
.recipe-estimate strong {
	color: var(--ink);
	font-size: 14px;
	font-weight: 650;
}
.recipe-estimate.short strong {
	color: var(--bad-ink);
}
.recipe-action {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	margin-top: auto;
	padding-top: 15px;
	border-top: 1px solid var(--line);
}
.qty-field {
	display: flex;
	align-items: center;
	gap: 7px;
}
.qty-field .input {
	width: 74px;
	height: 38px;
	font-size: 14px;
	text-align: center;
}
.qty-unit {
	color: var(--muted);
	font-size: 12.5px;
	font-weight: 600;
}
.recipe-btn {
	height: 38px;
	min-width: 84px;
	padding: 0 14px;
}
.recent-head {
	justify-content: space-between;
	padding: 16px 20px;
}
.recent-title {
	display: flex;
	align-items: baseline;
	gap: 10px;
	min-width: 0;
}
.recent-wh {
	color: var(--faint);
	font-size: 12px;
	text-align: right;
}
.recent-empty {
	padding: 32px 20px;
}
.res-table {
	display: flex;
	flex-direction: column;
}
.res-thead,
.res-row {
	display: grid;
	grid-template-columns: minmax(0, 2fr) minmax(120px, 1fr) minmax(110px, 1fr);
	gap: 16px;
	align-items: center;
	padding: 11px 20px;
}
.res-thead {
	border-top: 1px solid var(--line);
	border-bottom: 1px solid var(--line);
	background: #f8fafc;
	color: var(--faint);
	font-size: 10.5px;
	font-weight: 700;
	letter-spacing: 0.07em;
	text-transform: uppercase;
}
.res-row {
	border-bottom: 1px solid var(--line);
}
.res-row:last-child {
	border-bottom: 0;
}
.res-qty {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	line-height: 1.35;
	text-align: right;
}
.res-qty strong {
	font-size: 13.5px;
}
.res-time {
	color: var(--muted);
	font-size: 12.5px;
	text-align: right;
}
@media (max-width: 760px) {
	.prod-head {
		align-items: flex-start;
		flex-direction: column;
	}
	.wh-picker {
		align-items: flex-start;
	}
	.prod-head-bar {
		align-items: flex-start;
		flex-direction: column;
		gap: 10px;
	}
	.prod-head-bar .searchbox {
		width: 100%;
	}
	.recent-title {
		align-items: flex-start;
		flex-direction: column;
		gap: 2px;
	}
	.res-thead {
		display: none;
	}
	.res-row {
		grid-template-columns: minmax(0, 1fr) auto;
		padding: 13px 18px;
	}
	.res-time {
		grid-column: 1 / -1;
		text-align: left;
	}
}
</style>
