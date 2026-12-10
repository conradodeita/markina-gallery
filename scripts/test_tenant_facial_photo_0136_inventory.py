"""Inventory minimizes private data and detects peers/configuration drift."""

import copy
import json
import unittest
from unittest.mock import patch

from scripts import tenant_facial_photo_0136_inventory as inventory
from scripts.tenant_facial_photo_0136_contract import START, Refusal, digest
from scripts.test_facial_concurrency_0135 import original


def items_fixture():
    items = {}
    for index, (role, name) in enumerate(inventory.NAMES.items(), 1):
        item = original("api")
        item.update(Id=f"{index:064x}", Image="sha256:" + f"{index:064x}", Name="/" + name)
        item["Config"]["Labels"] = {"com.docker.compose.project": "markina-gallery",
                                   "com.docker.compose.service": role}
        item["Config"]["Env"] = ["PRIVATE=synthetic-do-not-print"]
        if role == "nginx":
            item["HostConfig"]["PortBindings"] = {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}
        items[item["Id"]] = item
    return items


class InventoryTests(unittest.TestCase):
    def test_fingerprint_is_deterministic_private_and_detects_peer_change(self):
        items = items_fixture()
        selected = inventory.selected_runtime(items)
        plan = inventory.project(items, selected, START, None)
        self.assertEqual(digest(plan), digest(inventory.project(dict(reversed(list(items.items()))), selected, START, None)))
        self.assertNotIn("synthetic-do-not-print", json.dumps(plan))
        self.assertEqual(plan["peers_count"], 7)
        changed = copy.deepcopy(items)
        changed[selected["face-search-worker"]["Id"]]["HostConfig"]["Memory"] += 1
        self.assertNotEqual(digest(plan), digest(inventory.project(changed, inventory.selected_runtime(changed), START, None)))

    def test_missing_foreign_and_unhealthy_runtime_fail_closed(self):
        items = items_fixture()
        first = next(iter(items))
        for edit in (lambda data: data.pop(first),
                     lambda data: data[first]["Config"]["Labels"].update({"com.docker.compose.project": "foreign"}),
                     lambda data: data[first]["State"].update({"Running": False})):
            changed = copy.deepcopy(items)
            edit(changed)
            with self.assertRaises(Refusal):
                inventory.selected_runtime(changed)

    def test_sql_is_fixed_read_only_and_cannot_kill_or_mutate(self):
        db = items_fixture()[f"{3:064x}"]
        calls = []

        def run(*args, **kwargs):
            calls.append((args, kwargs))
            return b"20261207_0135\n"

        self.assertEqual(inventory.schema(run, db), START)
        self.assertIn(b"BEGIN READ ONLY", calls[0][1]["data"])
        with self.assertRaisesRegex(Refusal, "query_out_of_scope"):
            inventory.sql(run, db, b"DELETE FROM tenant")
        self.assertEqual(len(calls), 1)

    def test_extra_active_api_is_refused_before_migration_or_preference_recovery(self):
        items = items_fixture()
        extra = copy.deepcopy(next(iter(items.values())))
        extra.update(Id="f" * 64, Name="/unexpected-extra-api")
        items[extra["Id"]] = extra
        with self.assertRaisesRegex(Refusal, "duplicate_active_runtime"):
            inventory.selected_runtime(items)

    def test_incomplete_collection_fails_without_service_mutations(self):
        from scripts import owner_wallet_release_stage as stage
        from scripts import web_only_release_host as web

        items = items_fixture()
        with patch.object(web, "containers", return_value=items), patch.object(web, "http_health"), \
                patch.object(inventory, "verify_web_base"), \
                patch.object(stage, "docker", side_effect=[START.encode(), b'{"jobs":{}}']) as run, \
                self.assertRaisesRegex(Refusal, "activity_invalid"):
            inventory.collect()
        self.assertTrue(all(call.args[0] == "exec" for call in run.call_args_list))


if __name__ == "__main__":
    unittest.main()
