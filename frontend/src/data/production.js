import { call, callGet } from '@/lib/api'

export function fetchProductionContext(warehouse) {
	return callGet('warehouse_app.warehouse_app.production.production_context', {
		warehouse: warehouse || undefined,
	})
}

export function createWorkOrder({ bom, qty, warehouse, uom, notes }) {
	return call('warehouse_app.warehouse_app.production.create_work_order', {
		bom,
		qty,
		warehouse,
		uom: uom || '',
		notes: notes || '',
	})
}
