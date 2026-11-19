import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from warehouse_app.warehouse_app.fulfillment import api
from warehouse_app.warehouse_app.fulfillment import packing_slip_page as page, permissions


class AccessDenied(Exception):
	pass


class MissingDocument(Exception):
	pass


class FakeDocument:
	def __init__(self, name=None, items=None, **fields):
		self.name = name
		self.items = items or []
		self.from_case_no = fields.get("from_case_no")
		self.stock_uom = fields.get("stock_uom")
		self.custom_driver = fields.get("custom_driver", "")
		self.custom_vehicle_no = fields.get("custom_vehicle_no", "")
		self.__dict__.update(fields)
		self.insert_kwargs = None
		self.save_kwargs = None

	def append(self, field, value):
		getattr(self, field).append(SimpleNamespace(**value))

	def insert(self, **kwargs):
		self.insert_kwargs = kwargs
		self.name = self.name or "PS-NEW"

	def save(self, **kwargs):
		self.save_kwargs = kwargs


class TestPackingSlipAccess(unittest.TestCase):
	def test_legacy_print_endpoint_requires_dn_read_before_listing_slips(self):
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			get_all=Mock(return_value=[]),
			db=SimpleNamespace(get_value=Mock()),
		)
		with patch.object(api, "frappe", frappe_mock), patch.object(api, "require_read"):
			with self.assertRaises(AccessDenied):
				api.get_packing_slips_print_html("DN-OTHER-COMPANY")

		frappe_mock.get_all.assert_not_called()
		frappe_mock.db.get_value.assert_not_called()

	def test_list_rejects_company_without_read_permission_before_queries(self):
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			get_list=Mock(return_value=[]),
			get_all=Mock(return_value=[]),
		)
		with (
			patch.object(page, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(page, "require_read"),
		):
			with self.assertRaises(AccessDenied):
				page.load_packing_slips("OTHER-COMPANY", "", "")

		frappe_mock.get_list.assert_not_called()
		frappe_mock.get_all.assert_not_called()

	def test_editor_rejects_sales_order_without_read_permission_before_lookup(self):
		so = SimpleNamespace(
			customer="CUST-OTHER",
			customer_name="Other Company Customer",
			po_no="PO-OTHER",
			delivery_date="2026-11-19",
		)
		dn_item = SimpleNamespace(
			item_code="ITEM-OTHER",
			item_name="Other Company Item",
			qty=1,
			uom="Nos",
			stock_uom="Nos",
			item_group="Other",
		)

		def get_value(doctype, _name, field=None, **_kwargs):
			if doctype == "Sales Order":
				return so
			if doctype == "Delivery Note" and field == "docstatus":
				return 0
			if doctype == "Delivery Note":
				return "OTHER-COMPANY"
			return None

		def get_all(doctype, filters, fields=None, pluck=None, **_kwargs):
			if doctype == "Delivery Note Item" and pluck == "parent":
				return ["DN-OTHER"]
			if doctype == "Delivery Note Item":
				return [dn_item]
			if doctype == "Packing Slip":
				return []
			if doctype == "Warehouse Fulfillment Profile":
				return []
			return []

		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			DoesNotExistError=MissingDocument,
			db=SimpleNamespace(get_value=Mock(side_effect=get_value)),
			get_all=Mock(side_effect=get_all),
			throw=lambda message, error: (_ for _ in ()).throw(error(message)),
		)
		with (
			patch.object(page, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(page, "require_read"),
		):
			with self.assertRaises(AccessDenied):
				page.load_packing_slip("SO-OTHER-COMPANY")

		frappe_mock.has_permission.assert_called_once_with(
			"Sales Order", doc="SO-OTHER-COMPANY", ptype="read"
		)

	def test_slip_save_requires_write_gate_before_loading_data(self):
		with (
			patch.object(page, "frappe", SimpleNamespace()),
			patch.object(page, "require_read"),
			patch.object(page, "require_write", side_effect=AccessDenied, create=True) as write_gate,
			patch.object(page, "load_packing_slip", side_effect=AssertionError("read reached before write gate")) as load,
		):
			with self.assertRaises(AccessDenied):
				page.save_packing_slip("SO-1", [])

		write_gate.assert_called_once()
		load.assert_not_called()

	def test_driver_save_requires_write_gate_before_listing_slips(self):
		with (
			patch.object(page, "frappe", SimpleNamespace()),
			patch.object(page, "require_read"),
			patch.object(page, "require_write", side_effect=AccessDenied, create=True) as write_gate,
			patch.object(page, "load_packing_slips", side_effect=AssertionError("list reached before write gate")) as load,
		):
			with self.assertRaises(AccessDenied):
				page.save_packing_driver("C", "2026-11-19", "Driver", "B-1")

		write_gate.assert_called_once()
		load.assert_not_called()

	def test_slip_writes_use_native_doc_permissions(self):
		dn = FakeDocument(name="DN-1", items=[FakeDocument(name="DN-ROW", item_code="ITEM-1", stock_uom="Pcs")])
		new_slip = FakeDocument()
		frappe_mock = SimpleNamespace(
			get_all=Mock(
				side_effect=[
					[SimpleNamespace(item_code="ITEM-1")],
					[SimpleNamespace(name="PS-EXTRA", from_case_no=2)],
				]
			),
			get_doc=Mock(return_value=dn),
			new_doc=Mock(return_value=new_slip),
			get_list=Mock(
				side_effect=[
					[SimpleNamespace(item_code="ITEM-1")],
					[SimpleNamespace(name="PS-EXTRA", from_case_no=2)],
				]
			),
			delete_doc=Mock(),
			db=SimpleNamespace(commit=Mock()),
		)
		lines = [{"item_code": "ITEM-1", "qty": 1, "koli_no": 1, "category": "dry", "berat": 0}]
		with (
			patch.object(page, "frappe", frappe_mock),
			patch.object(page, "require_read"),
			patch.object(page, "require_write", create=True),
			patch.object(page, "load_packing_slip", return_value={"editable": True, "delivery_note": "DN-1"}),
			patch.object(page, "validate_slip_lines", return_value=[]),
		):
			page.save_packing_slip("SO-1", lines)

		self.assertEqual(new_slip.insert_kwargs, {})
		self.assertEqual(new_slip.save_kwargs, {})
		frappe_mock.delete_doc.assert_called_once_with("Packing Slip", "PS-EXTRA", force=1)
		frappe_mock.db.commit.assert_not_called()

	def test_driver_updates_use_native_doc_permissions(self):
		slip = FakeDocument(name="PS-1")
		frappe_mock = SimpleNamespace(
			get_list=Mock(return_value=["PS-1"]),
			get_doc=Mock(return_value=slip),
			db=SimpleNamespace(set_value=Mock(), commit=Mock()),
		)
		with (
			patch.object(page, "frappe", frappe_mock),
			patch.object(page, "require_read"),
			patch.object(page, "require_write", create=True),
			patch.object(page, "load_packing_slips", return_value={"slips": [{"delivery_note": "DN-1", "editable": True}]}),
		):
			page.save_packing_driver("C", "2026-11-19", "Driver", "B-1")

		self.assertEqual(slip.save_kwargs, {})
		self.assertEqual((slip.custom_driver, slip.custom_vehicle_no), ("Driver", "B-1"))
		frappe_mock.db.set_value.assert_not_called()
		frappe_mock.db.commit.assert_not_called()
