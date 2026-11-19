import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from warehouse_app.warehouse_app.fulfillment.dispatch import submit_delivery_note
from warehouse_app.warehouse_app.fulfillment.generate import FulfillmentError


class TestDispatchPackingGuard(unittest.TestCase):
	def test_empty_dn_is_blocked_when_skipping_dry_packing(self):
		run_doc = SimpleNamespace(
			name="WFR-TEST",
			company="Test Company",
			sales_order="SO-TEST",
			status="READY_TO_DISPATCH",
			delivery_note="DN-TEST",
			dry_pick_list=None,
			frozen_pick_list=None,
			profile=None,
			policy_snapshot='{"skip_packing_dry": true}',
			short_pick_approval_required_snapshot=0,
			short_pick_status=None,
			short_pick_fingerprint=None,
		)
		dn = SimpleNamespace(
			name="DN-TEST",
			docstatus=0,
			modified="2026-11-19",
			items=[],
			reload=lambda: None,
		)
		frappe_mock = SimpleNamespace(
			session=SimpleNamespace(user="test@example.com"),
			db=SimpleNamespace(exists=lambda *_args: True),
			get_doc=Mock(side_effect=[run_doc, dn]),
			get_all=lambda *_args, **_kwargs: [],
			has_permission=lambda *_args, **_kwargs: True,
		)

		with (
			patch("warehouse_app.warehouse_app.fulfillment.dispatch.require_write"),
			patch("warehouse_app.warehouse_app.fulfillment.dispatch.frappe", frappe_mock),
			patch(
				"warehouse_app.warehouse_app.fulfillment.dispatch.begin_request",
				return_value={"scope": "test", "state": "mismatch"},
			),
		):
			with self.assertRaises(FulfillmentError) as error:
				submit_delivery_note("WFR-TEST", "request-key")

		self.assertEqual(error.exception.code, "DN_NOT_FULLY_PACKED")
