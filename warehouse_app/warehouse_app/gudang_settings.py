# W11: pengaturan gudang serah terima — UI tipis di atas dua field
# Manufacturing Settings milik production_app:
#   custom_default_handover_source_warehouse (kosong = ikut lot produksi)
#   custom_default_handover_warehouse        (gudang tujuan, wajib saat create)
# production_app tetap satu penulis alur serah terima (R11): page ini hanya
# membaca/menulis NILAI setting-nya; endpoint & validasi di sana tak disentuh.
# W19: field ketiga milik app ini sendiri (Warehouse App Settings) — daftar
# item yang boleh dipakai group request box bersama.

import json

import frappe

SETTING_FIELDS = {
	"source": "custom_default_handover_source_warehouse",
	"target": "custom_default_handover_warehouse",
}
ROLES_SET = ("System Manager", "Stock Manager", "Stock User")
GROUP_SETTING = "Warehouse App Settings"
PRODUCTION_RECIPE_DOCTYPE = "Warehouse App Production Recipe"


def _require_set_access():
	if not any(role in frappe.get_roles() for role in ROLES_SET):
		frappe.throw(
			frappe._("Hanya System Manager, Stock Manager, atau Stock User yang dapat mengubah pengaturan."),
			frappe.PermissionError,
		)


def _clean_warehouse(value, label):
	"""Kosong berarti 'tidak diatur'; selain itu harus Warehouse non-group."""
	value = (value or "").strip()
	if not value:
		return None
	if not frappe.db.exists("Warehouse", value) or frappe.db.get_value(
		"Warehouse", value, "is_group"
	):
		frappe.throw(frappe._("{0} bukan gudang yang valid.").format(label))
	return value


def _handover_fields_available() -> bool:
	# Test/fresh sites may not install production_app, which owns this DocType.
	if not frappe.db.table_exists("Manufacturing Settings"):
		return False
	return all(
		frappe.db.has_column("Manufacturing Settings", fieldname)
		for fieldname in SETTING_FIELDS.values()
	)


@frappe.whitelist()
def get_handover_settings():
	if not _handover_fields_available():
		return {"source": "", "target": ""}
	return {
		"source": frappe.db.get_single_value("Manufacturing Settings", SETTING_FIELDS["source"])
		or "",
		"target": frappe.db.get_single_value("Manufacturing Settings", SETTING_FIELDS["target"])
		or "",
	}


@frappe.whitelist()
def warehouse_options():
	"""Daftar gudang non-group aktif untuk dropdown settings."""
	return frappe.get_all(
		"Warehouse",
		filters={"is_group": 0, "disabled": 0},
		fields=["name"],
		order_by="name",
		pluck="name",
		limit=0,
	)


@frappe.whitelist()
def set_handover_warehouses(source=None, target=None):
	_require_set_access()
	if not _handover_fields_available():
		frappe.throw(
			frappe._("Handover settings fields are not installed on this site."),
			frappe.ValidationError,
		)
	source = _clean_warehouse(source, "Source Warehouse")
	target = _clean_warehouse(target, "Target Warehouse")
	frappe.db.set_single_value("Manufacturing Settings", SETTING_FIELDS["source"], source)
	frappe.db.set_single_value("Manufacturing Settings", SETTING_FIELDS["target"], target)
	frappe.db.commit()
	return {"ok": True, "source": source or "", "target": target or ""}


@frappe.whitelist()
def get_group_items():
	"""Daftar item yang boleh dipakai group request (W19) + peta nama item
	(W20 — UI menampilkan nama, bukan kode saja)."""
	_require_set_access()
	items = frappe.get_all(
		"Warehouse App Group Item",
		filters={"parent": GROUP_SETTING, "parenttype": GROUP_SETTING},
		order_by="idx asc",
		pluck="item",
		limit=0,
	)
	names = {}
	if items:
		rows = frappe.get_all(
			"Item", filters={"name": ["in", items]}, fields=["name", "item_name"], limit=0
		)
		names = {row.name: row.item_name for row in rows}
	return {"items": items, "names": names}


@frappe.whitelist()
def set_group_items(items=None):
	"""Ganti seluruh daftar item grup (replace wholesale). Item wajib ada di
	tabItem; duplikat dibuang; urutan mengikuti input."""
	_require_set_access()
	parsed = items
	if isinstance(parsed, str):
		try:
			parsed = json.loads(parsed)
		except ValueError:
			frappe.throw(frappe._("Format items tidak valid"))
	if parsed is None:
		parsed = []
	if not isinstance(parsed, list):
		frappe.throw(frappe._("Format items tidak valid"))
	ordered = []
	for raw in parsed:
		item = str(raw or "").strip()
		if item and item not in ordered:
			ordered.append(item)
	invalid = [item for item in ordered if not frappe.db.exists("Item", item)]
	if invalid:
		frappe.throw(frappe._("Item tidak ditemukan: {0}").format(", ".join(invalid)))
	doc = frappe.get_doc(GROUP_SETTING)
	doc.set("group_items", [{"item": item} for item in ordered])
	doc.save()
	frappe.db.commit()
	return {"ok": True, "items": ordered}


def _configured_production_boms():
	if not frappe.db.table_exists(PRODUCTION_RECIPE_DOCTYPE):
		return []
	return frappe.get_all(
		PRODUCTION_RECIPE_DOCTYPE,
		filters={"parent": GROUP_SETTING, "parenttype": GROUP_SETTING},
		order_by="idx asc",
		pluck="bom",
		limit=0,
	)


def _production_bom_rows(names):
	if not names:
		return []
	rows = frappe.get_all(
		"BOM",
		filters={"name": ["in", names]},
		fields=["name", "item", "quantity", "uom"],
		limit=0,
	)
	by_name = {row.name: row for row in rows}
	item_names = {
		row.name: row.item_name
		for row in frappe.get_all(
			"Item",
			filters={"name": ["in", [row.item for row in rows] or [""]]},
			fields=["name", "item_name"],
			limit=0,
		)
	}
	return [
		{
			"bom": by_name[name].name,
			"item": by_name[name].item,
			"item_name": item_names.get(by_name[name].item) or by_name[name].item,
			"quantity": by_name[name].quantity,
			"uom": by_name[name].uom,
		}
		for name in names
		if name in by_name
	]


@frappe.whitelist()
def get_production_boms():
	"""BOMs selected for the warehouse Production page."""
	_require_set_access()
	return {"boms": _production_bom_rows(_configured_production_boms())}


@frappe.whitelist()
def search_production_boms(txt=None):
	"""Search active BOMs by BOM name, item code, or item name."""
	_require_set_access()
	txt = str(txt or "").strip()
	if not txt:
		return []
	like = f"%{txt}%"
	rows = frappe.get_all(
		"BOM",
		filters={"docstatus": 1, "is_active": 1},
		or_filters=[["name", "like", like], ["item", "like", like]],
		fields=["name", "item"],
		order_by="modified desc",
		limit=20,
	)
	item_codes = frappe.get_all(
		"Item",
		filters={"item_name": ["like", like]},
		pluck="name",
		limit=20,
	)
	if item_codes:
		rows += frappe.get_all(
			"BOM",
			filters={"docstatus": 1, "is_active": 1, "item": ["in", item_codes]},
			fields=["name", "item"],
			order_by="modified desc",
			limit=20,
		)
	unique = {}
	for row in rows:
		unique.setdefault(row.name, row)
	item_names = {
		row.name: row.item_name
		for row in frappe.get_all(
			"Item",
			filters={"name": ["in", [row.item for row in unique.values()] or [""]]},
			fields=["name", "item_name"],
			limit=0,
		)
	}
	return [
		{
			"value": row.name,
			"label": f"{item_names.get(row.item) or row.item} · {row.name}",
			"item": row.item,
			"item_name": item_names.get(row.item) or row.item,
		}
		for row in unique.values()
	]


@frappe.whitelist()
def set_production_boms(boms=None):
	"""Replace the warehouse Production recipe list wholesale."""
	_require_set_access()
	parsed = boms
	if isinstance(parsed, str):
		try:
			parsed = json.loads(parsed)
		except ValueError:
			frappe.throw(frappe._("Format boms tidak valid"))
	if parsed is None:
		parsed = []
	if not isinstance(parsed, list):
		frappe.throw(frappe._("Format boms tidak valid"))
	ordered = []
	for raw in parsed:
		name = str(raw or "").strip()
		if name and name not in ordered:
			ordered.append(name)
	invalid = []
	for name in ordered:
		row = frappe.db.get_value("BOM", name, ["docstatus", "is_active"], as_dict=True)
		if not row or row.docstatus != 1 or not row.is_active:
			invalid.append(name)
	if invalid:
		frappe.throw(frappe._("BOM tidak aktif: {0}").format(", ".join(invalid)))
	doc = frappe.get_doc(GROUP_SETTING)
	doc.set("production_boms", [{"bom": name} for name in ordered])
	doc.save()
	frappe.db.commit()
	return {"ok": True, "boms": _production_bom_rows(ordered)}

