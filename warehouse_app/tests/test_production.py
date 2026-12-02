import frappe
from frappe.tests import IntegrationTestCase

from warehouse_app.warehouse_app.production import (
	_allowed_warehouses,
	create_work_order,
	production_context,
)

FG_WAREHOUSE = "Gudang Barang Jadi - JURI"


def configure_recipe(bom_name):
	settings = frappe.get_doc("Warehouse App Settings")
	original = [row.bom for row in settings.production_boms]
	if bom_name not in original:
		settings.set("production_boms", [{"bom": name} for name in original + [bom_name]])
		settings.save(ignore_permissions=True)
	return original


def restore_recipes(names):
	settings = frappe.get_doc("Warehouse App Settings")
	settings.set("production_boms", [{"bom": name} for name in names])
	settings.save(ignore_permissions=True)


class TestWarehouseProduction(IntegrationTestCase):
	def test_context_exposes_only_the_two_warehouses(self):
		context = production_context()
		self.assertEqual(len(context["warehouses"]), 2)
		self.assertEqual(
			{row["label"] for row in context["warehouses"]},
			{"Bahan Baku", "Barang Jadi"},
		)
		self.assertTrue(context["selected_warehouse"])

	def test_create_finishes_work_order_and_moves_stock(self):
		warehouse = next(
			(row for row in _allowed_warehouses() if row["name"] == FG_WAREHOUSE),
			None,
		)
		if not warehouse:
			self.skipTest("Gudang Barang Jadi - JURI is not configured")

		bom = frappe.get_doc(
			{
				"doctype": "BOM",
				"item": "BB26008",
				"quantity": 1,
				"uom": "kg",
				"company": warehouse["company"],
				"items": [
					{
						"item_code": "BB26001",
						"qty": 2,
						"uom": "Pcs",
						"stock_uom": "Pcs",
					}
				],
			}
		)
		bom.flags.ignore_permissions = True
		bom.insert(ignore_permissions=True)
		bom.submit()
		original_recipes = configure_recipe(bom.name)
		self.assertIn(bom.name, [row["name"] for row in production_context(warehouse["name"])["boms"]])

		before_material = frappe.db.get_value(
			"Bin", {"item_code": "BB26001", "warehouse": warehouse["name"]}, "actual_qty"
		)
		before_output = frappe.db.get_value(
			"Bin", {"item_code": "BB26008", "warehouse": warehouse["name"]}, "actual_qty"
		)
		result = None
		try:
			result = create_work_order(bom.name, 1, warehouse["name"], uom="kg")
			self.assertEqual(frappe.db.get_value("Work Order", result["work_order"], "status"), "Completed")
			self.assertEqual(frappe.db.get_value("Stock Entry", result["stock_entry"], "docstatus"), 1)
			self.assertEqual(
				frappe.db.get_value(
					"Bin", {"item_code": "BB26001", "warehouse": warehouse["name"]}, "actual_qty"
				),
				before_material - 2,
			)
			self.assertEqual(
				frappe.db.get_value(
					"Bin", {"item_code": "BB26008", "warehouse": warehouse["name"]}, "actual_qty"
				),
				before_output + 1,
			)
		finally:
			if result:
				se = frappe.get_doc("Stock Entry", result["stock_entry"])
				se.flags.ignore_permissions = True
				se.cancel()
				wo = frappe.get_doc("Work Order", result["work_order"])
				wo.flags.ignore_permissions = True
				wo.cancel()
			restore_recipes(original_recipes)
			bom.reload()
			if bom.docstatus == 1:
				bom.flags.ignore_permissions = True
				bom.cancel()
			frappe.delete_doc("BOM", bom.name, force=True, ignore_permissions=True)

	def test_rejects_unselected_bom(self):
		with self.assertRaises(Exception):
			create_work_order("BOM-PJ260016-003", 1, FG_WAREHOUSE)

	def test_rejects_warehouse_outside_the_allowlist(self):
		with self.assertRaises(Exception):
			create_work_order("BOM-PJ260016-003", 1, "Gudang Produksi - JURI")
