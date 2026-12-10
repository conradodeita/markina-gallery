"""Contracts derived from the approved 0136 proposal and immutable product."""

import unittest

from scripts import tenant_facial_photo_0136_contract as contract


class ContractTests(unittest.TestCase):
    def test_exact_integrated_product_and_migration(self):
        contract.verify_source(contract.PRODUCT)
        body = contract.git("show", contract.PRODUCT + ":" + contract.MIGRATION)
        contract.verify_chain("20261207_0135", "20261209_0136", body)
        for start, final, source in ((contract.FINAL, contract.START, body),
                                     (contract.START, contract.FINAL, body + b"# changed")):
            with self.assertRaisesRegex(contract.Refusal, "migration_changed"):
                contract.verify_chain(start, final, source)

    def test_invalid_support_cannot_reach_git(self):
        for value in ("main", "a" * 39, None, "$(command)"):
            with self.assertRaisesRegex(contract.Refusal, "support_invalid"):
                contract.verify_source(value)

    def test_web_image_is_bound_to_published_source_with_identical_baseline_tree(self):
        contract.verify_web_base(contract.WEB_IMAGE)
        with self.assertRaisesRegex(contract.Refusal, "web_baseline_image_changed"):
            contract.verify_web_base("sha256:" + "0" * 64)

    def test_only_reviewed_entry_sources_change(self):
        before = {path: contract.git("show", contract.BASE + ":backend/" + path)
                  for path in contract.API_MODULES[:2]}
        before["app/facial/search_worker.py"] = b"effective engine source"
        after = before | contract.reviewed_sources()
        self.assertEqual(len(contract.prove_api_sources(before, after)), 64)
        after["app/facial/search_worker.py"] = b"regressed engine"
        with self.assertRaisesRegex(contract.Refusal, "unreviewed_source_changed"):
            contract.prove_api_sources(before, after)
        with self.assertRaisesRegex(contract.Refusal, "source_scope_changed"):
            contract.prove_api_sources(before, contract.reviewed_sources())
        with self.assertRaisesRegex(contract.Refusal, "original_source_changed"):
            contract.prove_api_sources(before | {"app/main.py": b"unknown baseline"},
                                      before | contract.reviewed_sources())


if __name__ == "__main__":
    unittest.main()
