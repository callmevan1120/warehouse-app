import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from warehouse_app.warehouse_app.doctype.delivery_manifest import delivery_manifest as manifest
from warehouse_app.warehouse_app.fulfillment import permissions


class AccessDenied(Exception):
	pass


class FakeManifest:
	def __init__(self, name=None, company=None):
		self.name = name
		self.company = company
		self.delivery_date = "2026-11-19"
		self.docstatus = 0
		self.box_big_depart = 0
		self.box_small_depart = 0
		self.box_big_return = 0
		self.box_small_return = 0
		self.regions = []
		self.outlets = []
		self.insert_kwargs = None
		self.save_kwargs = None

	def append(self, field, value):
		getattr(self, field).append(SimpleNamespace(**value))

	def insert(self, **kwargs):
		self.insert_kwargs = kwargs
		self.name = self.name or "MANIFEST-1"

	def save(self, **kwargs):
		self.save_kwargs = kwargs


class TestManifestAccess(unittest.TestCase):
	def test_candidates_reject_unreadable_company_before_query(self):
		frappe_mock = SimpleNamespace(
			get_roles=Mock(return_value=["Stock User"]),
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			get_all=Mock(return_value=[]),
			get_list=Mock(return_value=[]),
		)
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
		):
			with self.assertRaises(AccessDenied):
				manifest.manifest_candidates("OTHER-COMPANY", "2026-11-19")

		frappe_mock.get_all.assert_not_called()
		frappe_mock.get_list.assert_not_called()

	def test_manifest_list_rejects_unreadable_company_before_query(self):
		frappe_mock = SimpleNamespace(
			get_roles=Mock(return_value=["Stock User"]),
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			get_all=Mock(return_value=[]),
			get_list=Mock(return_value=[]),
		)
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(manifest, "is_manifest_driver_only", return_value=False),
		):
			with self.assertRaises(AccessDenied):
				manifest.get_manifests("OTHER-COMPANY", "2026-11-19")

		frappe_mock.get_all.assert_not_called()
		frappe_mock.get_list.assert_not_called()

	def test_manifest_detail_rejects_unreadable_document_before_load(self):
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			get_doc=Mock(return_value=FakeManifest(name="MANIFEST-OTHER", company="OTHER-COMPANY")),
		)
		with patch.object(manifest, "frappe", frappe_mock):
			with self.assertRaises(AccessDenied):
				manifest.get_manifest("MANIFEST-OTHER")

		frappe_mock.get_doc.assert_not_called()

	def test_new_manifest_rejects_unreadable_company_before_create(self):
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=False),
			PermissionError=AccessDenied,
			new_doc=Mock(return_value=FakeManifest()),
			db=SimpleNamespace(exists=Mock(return_value=False), commit=Mock()),
		)
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(manifest, "require_manifest_write", create=True),
			patch.object(manifest, "is_manifest_driver_only", return_value=False),
		):
			with self.assertRaises(AccessDenied):
				manifest.save_manifest({"company": "OTHER-COMPANY", "delivery_date": "2026-11-19"})

		frappe_mock.new_doc.assert_not_called()

	def test_manifest_rejects_delivery_note_from_another_company(self):
		doc = FakeManifest(company="ALLOWED-COMPANY")
		dn = SimpleNamespace(company="OTHER-COMPANY", customer="CUST-1", customer_name="Customer")
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=True),
			PermissionError=AccessDenied,
			ValidationError=ValueError,
			new_doc=Mock(return_value=doc),
			get_doc=Mock(return_value=dn),
			db=SimpleNamespace(
				exists=Mock(return_value=True),
				get_value=Mock(return_value=0),
				commit=Mock(),
			),
		)
		payload = {
			"company": "ALLOWED-COMPANY",
			"delivery_date": "2026-11-19",
			"outlets": [{"delivery_note": "DN-OTHER"}],
		}
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(manifest, "require_manifest_write", create=True),
			patch.object(manifest, "is_manifest_driver_only", return_value=False),
		):
			with self.assertRaises(AccessDenied):
				manifest.save_manifest(payload)

		self.assertIsNone(doc.insert_kwargs)

	def test_stock_user_manifest_path_only_changes_driver_fields(self):
		region = SimpleNamespace(region="Region A", driver="Old", vehicle="OLD-1", dry_koli=2)
		doc = FakeManifest(name="MANIFEST-1", company="ALLOWED-COMPANY")
		doc.regions = [region]
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=True),
			PermissionError=AccessDenied,
			ValidationError=ValueError,
			db=SimpleNamespace(exists=Mock(return_value=True)),
			get_doc=Mock(return_value=doc),
		)
		payload = {
			"name": "MANIFEST-1",
			"company": "ALLOWED-COMPANY",
			"regions": [{"region": "Region A", "driver": "New", "vehicle": "NEW-1", "dry_koli": 999}],
		}
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(manifest, "require_manifest_write"),
			patch.object(manifest, "is_manifest_driver_only", return_value=True),
		):
			manifest.save_manifest(payload)

		self.assertEqual((region.driver, region.vehicle, region.dry_koli), ("New", "NEW-1", 2))
		self.assertEqual(doc.save_kwargs, {"ignore_permissions": True})

	def test_new_manifest_uses_native_insert_permissions(self):
		doc = FakeManifest()
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=True),
			PermissionError=AccessDenied,
			ValidationError=ValueError,
			new_doc=Mock(return_value=doc),
			db=SimpleNamespace(exists=Mock(return_value=False)),
		)
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(manifest, "require_manifest_write", create=True),
			patch.object(manifest, "is_manifest_driver_only", return_value=False),
		):
			manifest.save_manifest({"company": "ALLOWED-COMPANY", "delivery_date": "2026-11-19"})

		self.assertEqual(doc.insert_kwargs, {})
		self.assertIsNone(doc.save_kwargs)

	def test_existing_manifest_uses_native_save_permissions(self):
		doc = FakeManifest(name="MANIFEST-1", company="ALLOWED-COMPANY")
		frappe_mock = SimpleNamespace(
			has_permission=Mock(return_value=True),
			PermissionError=AccessDenied,
			ValidationError=ValueError,
			db=SimpleNamespace(exists=Mock(return_value=True)),
			get_doc=Mock(return_value=doc),
		)
		with (
			patch.object(manifest, "frappe", frappe_mock),
			patch.object(permissions, "frappe", frappe_mock),
			patch.object(manifest, "require_manifest_write", create=True),
			patch.object(manifest, "is_manifest_driver_only", return_value=False),
		):
			manifest.save_manifest({"name": "MANIFEST-1", "company": "ALLOWED-COMPANY"})

		self.assertEqual(doc.save_kwargs, {})
