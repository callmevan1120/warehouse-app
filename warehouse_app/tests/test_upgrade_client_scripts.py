import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from warehouse_app import upgrade


class TestRetireClientScripts(unittest.TestCase):
	def test_retires_legacy_sr_client_and_server_scripts(self):
		client_names = {
			"warehouse-app-w23-stock-reconciliation-uom",
			"warehouse-app-w26-stock-count-import",
		}
		client_docs = {
			name: SimpleNamespace(enabled=1, flags=SimpleNamespace(ignore_permissions=0), save=Mock())
			for name in client_names
		}
		server_doc = SimpleNamespace(disabled=0, flags=SimpleNamespace(ignore_permissions=0), save=Mock())

		def get_all(doctype, filters, pluck):
			if doctype == "Client Script" and upgrade.SR_LIST_SCRIPT_MARKER in filters["script"][1]:
				return ["legacy-w25-list"]
			return []

		def exists(doctype, name):
			return name in client_names if doctype == "Client Script" else name == "sr_auto_populate_before_after"

		def get_doc(doctype, name):
			return client_docs[name] if doctype == "Client Script" else server_doc

		frappe_mock = SimpleNamespace(
			get_all=Mock(side_effect=get_all),
			get_doc=Mock(side_effect=get_doc),
			delete_doc=Mock(),
			clear_cache=Mock(),
			db=SimpleNamespace(exists=Mock(side_effect=exists), commit=Mock()),
		)

		with patch.object(upgrade, "frappe", frappe_mock):
			upgrade.retire_client_scripts()

		self.assertEqual({doc.enabled for doc in client_docs.values()}, {0})
		self.assertEqual(server_doc.disabled, 1)
		frappe_mock.delete_doc.assert_called_once()
