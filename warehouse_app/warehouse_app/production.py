# Copyright (c) 2026, Muhammad Yusuf Tri Daryanto
# License: MIT

"""Warehouse production from native BOMs.

The warehouse does not plan production. It selects a warehouse BOM, enters a
quantity, and the system creates **and finishes** a native Work Order in one
request: a Manufacture Stock Entry consumes the BOM materials and produces the
output immediately.

Only BOMs listed in Warehouse App Settings > Production Recipes are exposed.
The warehouse user chooses between the two configured working warehouses; the
selected warehouse is both source and finished-goods warehouse.
"""

from __future__ import annotations

import math

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

SOURCE_SETTING = "custom_default_form_order_source_warehouse"
FG_SETTING = "custom_default_handover_warehouse"
SETTINGS_DOCTYPE = "Warehouse App Settings"
RECIPE_DOCTYPE = "Warehouse App Production Recipe"
WAREHOUSE_ROLES = ("System Manager", "Stock Manager", "Stock User", "Gudang Barang Jadi")


def _require_role() -> None:
	roles = set(frappe.get_roles())
	if not roles.intersection(WAREHOUSE_ROLES):
		frappe.throw(_("Only warehouse users can create Work Orders."), frappe.PermissionError)


def _allowed_warehouses() -> list[dict]:
	source = frappe.db.get_single_value("Manufacturing Settings", SOURCE_SETTING)
	fg = frappe.db.get_single_value("Manufacturing Settings", FG_SETTING)
	missing = [
		label
		for label, value in (("Raw material warehouse", source), ("Finished goods warehouse", fg))
		if not value
	]
	if missing:
		frappe.throw(
			_("{0} is not configured in Manufacturing Settings.").format(", ".join(missing))
		)

	names = list(dict.fromkeys([source, fg]))
	rows = {
		row.name: row
		for row in frappe.get_all(
			"Warehouse",
			filters={"name": ("in", names), "is_group": 0, "disabled": 0},
			fields=["name", "company"],
		)
	}
	missing = [name for name in names if name not in rows]
	if missing:
		frappe.throw(_("Warehouse not found or disabled: {0}").format(", ".join(missing)))
	companies = {rows[name].company for name in names}
	if len(companies) != 1:
		frappe.throw(_("The two production warehouses must belong to the same company."))

	return [
		{"name": source, "label": "Bahan Baku", "company": rows[source].company},
		{"name": fg, "label": "Barang Jadi", "company": rows[fg].company},
	]


def _warehouse_from_arg(warehouse: str | None, allowed: list[dict]) -> dict:
	names = [row["name"] for row in allowed]
	if not warehouse:
		return allowed[-1]
	if warehouse not in names:
		frappe.throw(_("Warehouse must be one of: {0}").format(", ".join(names)))
	return next(row for row in allowed if row["name"] == warehouse)


def _stock_qty(item_code: str, warehouse: str) -> float:
	return flt(
		frappe.db.get_value(
			"Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty"
		)
	)


def _display_uom(item_code: str) -> tuple[str, float]:
	"""Preferred UOM for the quantity input (e.g. Botol = 250 g)."""
	stock_uom = frappe.db.get_value("Item", item_code, "stock_uom") or ""
	rows = frappe.get_all(
		"UOM Conversion Detail",
		filters={
			"parent": item_code,
			"parenttype": "Item",
			"uom": ("!=", stock_uom),
		},
		fields=["uom", "conversion_factor"],
		order_by="idx asc",
		limit=1,
	)
	if rows and flt(rows[0].conversion_factor) > 0:
		return rows[0].uom, flt(rows[0].conversion_factor)
	return stock_uom, 1.0


def _configured_bom_names() -> list[str]:
	if not frappe.db.table_exists(RECIPE_DOCTYPE):
		return []
	return frappe.get_all(
		RECIPE_DOCTYPE,
		filters={"parent": SETTINGS_DOCTYPE, "parenttype": SETTINGS_DOCTYPE},
		fields=["bom"],
		order_by="idx asc",
		limit=0,
		pluck="bom",
	)


def _active_boms(company: str, names: list[str]) -> list[dict]:
	if not names:
		return []
	rows = frappe.get_all(
		"BOM",
		filters={
			"docstatus": 1,
			"is_active": 1,
			"company": company,
			"name": ("in", names),
		},
		fields=["name", "item", "quantity"],
		limit=200,
	)
	order = {name: idx for idx, name in enumerate(names)}
	return sorted(rows, key=lambda row: order.get(row.name, len(order)))


def _bom_materials(bom_name: str) -> list[dict]:
	rows = frappe.get_all(
		"BOM Item",
		filters={"parent": bom_name, "parenttype": "BOM"},
		fields=["item_code", "qty", "stock_uom"],
		order_by="idx asc",
	)
	names = {row.item_code for row in rows}
	item_names = {
		row.name: row.item_name
		for row in frappe.get_all(
			"Item",
			filters={"name": ("in", list(names) or [""])},
			fields=["name", "item_name"],
		)
	}
	for row in rows:
		row.item_name = item_names.get(row.item_code) or row.item_code
	return rows


@frappe.whitelist()
def production_context(warehouse: str | None = None):
	"""Warehouse BOMs and recent Work Orders for the selected warehouse."""
	_require_role()
	allowed = _allowed_warehouses()
	selected = _warehouse_from_arg(warehouse, allowed)
	company = selected["company"]

	configured = _configured_bom_names()
	boms = _active_boms(company, configured)
	out = []
	for bom in boms:
		item = frappe.db.get_value(
			"Item",
			bom.item,
			["item_name", "stock_uom", "item_group"],
			as_dict=True,
		)
		display_uom, factor = _display_uom(bom.item)
		materials = []
		can_make = True
		for row in _bom_materials(bom.name):
			available = _stock_qty(row.item_code, selected["name"])
			materials.append(
				{
					"item_code": row.item_code,
					"item_name": row.item_name,
					"qty": flt(row.qty),
					"stock_uom": row.stock_uom or "",
					"available_qty": available,
				}
			)
			if available < flt(row.qty):
				can_make = False
		out.append(
			{
				"name": bom.name,
				"production_item": bom.item,
				"item_name": (item.item_name if item else None) or bom.item,
				"item_group": item.item_group if item else "",
				"stock_uom": (item.stock_uom if item else None) or "",
				"quantity": flt(bom.quantity),
				"display_uom": display_uom,
				"conversion_factor": factor,
				"display_quantity": flt(bom.quantity) / factor if factor else flt(bom.quantity),
				"materials": materials,
				"can_make": can_make,
			}
		)

	recent = []
	item_codes = [bom.item for bom in boms]
	if item_codes:
		try:
			recent = frappe.get_list(
				"Work Order",
				filters={
					"docstatus": 1,
					"status": "Completed",
					"source_warehouse": selected["name"],
					"fg_warehouse": selected["name"],
					"production_item": ("in", item_codes),
				},
				fields=[
					"name",
					"production_item",
					"qty",
					"produced_qty",
					"status",
					"creation",
				],
				order_by="creation desc",
				limit=10,
			)
		except frappe.PermissionError:
			pass
	recent_names = {row.production_item for row in recent}
	recent_items = {
		row.name: row
		for row in frappe.get_all(
			"Item",
			filters={"name": ("in", list(recent_names) or [""])},
			fields=["name", "item_name", "stock_uom"],
		)
	}
	for row in recent:
		item = recent_items.get(row.production_item)
		row.item_name = (item.item_name if item else None) or row.production_item
		row.item_uom = (item.stock_uom if item else None) or ""
		display_uom, factor = _display_uom(row.production_item)
		row.display_uom = display_uom
		row.display_qty = flt(row.qty) / factor if factor else flt(row.qty)

	return {
		"warehouses": allowed,
		"selected_warehouse": selected["name"],
		"recipes_configured": bool(configured),
		"boms": out,
		"recent_work_orders": recent,
	}


@frappe.whitelist()
def create_work_order(
	bom: str,
	qty,
	warehouse: str,
	uom: str | None = None,
	notes: str | None = None,
):
	"""Create and finish a Work Order = consume materials and produce stock."""
	_require_role()
	allowed = _allowed_warehouses()
	selected = _warehouse_from_arg(warehouse, allowed)
	qty = flt(qty)
	if qty <= 0 or not math.isfinite(qty):
		frappe.throw(_("Quantity must be greater than zero."))

	bom_doc = frappe.get_doc("BOM", bom)
	if bom_doc.docstatus != 1 or not bom_doc.is_active:
		frappe.throw(_("BOM {0} is not active.").format(bom))
	if bom_doc.company != selected["company"]:
		frappe.throw(_("BOM {0} belongs to another company.").format(bom))
	if bom_doc.name not in _configured_bom_names():
		frappe.throw(_("BOM {0} is not selected in Warehouse App Settings.").format(bom))
	if flt(bom_doc.quantity) <= 0:
		frappe.throw(_("BOM {0} has no output quantity.").format(bom))

	stock_uom = frappe.db.get_value("Item", bom_doc.item, "stock_uom")
	factor = 1.0
	if uom and uom != stock_uom:
		factor = flt(
			frappe.db.get_value(
				"UOM Conversion Detail",
				{"parent": bom_doc.item, "parenttype": "Item", "uom": uom},
				"conversion_factor",
			)
		)
		if factor <= 0:
			frappe.throw(_("UOM {0} is not configured for {1}.").format(uom, bom_doc.item))
	stock_qty = qty * factor
	if stock_qty <= 0 or not math.isfinite(stock_qty):
		frappe.throw(_("Quantity must be greater than zero."))

	if frappe.db.get_value("Item", bom_doc.item, "has_batch_no"):
		frappe.throw(_("Batch output is not supported yet for warehouse production."))

	bom_factor = stock_qty / flt(bom_doc.quantity)
	for row in bom_doc.items:
		if frappe.db.get_value("Item", row.item_code, "has_batch_no"):
			frappe.throw(
				_("Batch material {0} is not supported yet for warehouse production.").format(
					row.item_code
				)
			)
		required = flt(row.qty) * bom_factor
		available = _stock_qty(row.item_code, selected["name"])
		# shortcut: total Bin qty, not batch-level reservation; upgrade when
		# batch/lot-specific production picking is required.
		if available < required:
			frappe.throw(
				_("Material {0} is short by {1} in {2}.").format(
					row.item_code, flt(required - available, 6), selected["name"]
				)
			)

	wo = frappe.new_doc("Work Order")
	wo.company = selected["company"]
	wo.production_item = bom_doc.item
	wo.bom_no = bom_doc.name
	wo.qty = stock_qty
	wo.skip_transfer = 1
	wo.source_warehouse = selected["name"]
	wo.fg_warehouse = selected["name"]
	wo.planned_start_date = now_datetime()
	wo.flags.ignore_permissions = True
	wo.insert()
	wo.submit()

	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	se = frappe.get_doc(make_stock_entry(wo.name, "Manufacture", qty=stock_qty))
	se.remarks = _("Warehouse production {0} by {1}").format(bom_doc.name, frappe.session.user)
	se.flags.ignore_permissions = True
	se.insert()
	se.submit()

	wo.reload()
	wo.add_comment(
		"Comment",
		text=_("Created and finished from Warehouse App by {0}; Stock Entry {1}").format(
			frappe.session.user, se.name
		),
	)
	if notes:
		wo.add_comment("Comment", text=notes)

	return {
		"work_order": wo.name,
		"stock_entry": se.name,
		"status": wo.status,
		"production_item": wo.production_item,
		"item_name": frappe.db.get_value("Item", wo.production_item, "item_name"),
		"qty": stock_qty,
		"uom": stock_uom,
		"display_qty": qty,
		"display_uom": uom or stock_uom,
		"source_warehouse": wo.source_warehouse,
		"fg_warehouse": wo.fg_warehouse,
	}
