"""An occupied reviewed attempt must fail before any probe, build or image tagging."""

import unittest
from unittest.mock import Mock, patch

from scripts import tenant_facial_photo_0136_artifacts as artifacts
from scripts.tenant_facial_photo_0136_contract import PRODUCT, Refusal
from scripts.tenant_facial_photo_0136_contract import candidate_tag as reference


class AttemptTagTests(unittest.TestCase):
    def test_new_revision_has_its_own_slots_and_leaves_partial_previous_images_intact(self):
        previous = "1" * 40
        current = "2" * 40
        images = {
            f"pyp-facial-photo-0136-api:{PRODUCT}": "sha256:" + "a" * 64,
            reference("api", previous): "sha256:" + "b" * 64,
        }
        retained = dict(images)
        calls = []

        def run(*args):
            calls.append(args)
            tag = args[-1].removeprefix("reference=")
            return images.get(tag, "").encode()

        slots = artifacts.candidate_slots(run, current)
        self.assertEqual(set(slots), {"api", "web"})
        self.assertEqual(slots["api"].split(":")[1], PRODUCT + "-" + current)
        self.assertNotEqual(slots["api"], slots["web"])
        self.assertNotIn(slots["api"], retained)
        self.assertEqual(images, retained)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call[:2] == ("image", "ls") for call in calls))
        observed = artifacts.prepared_images(run, current)
        self.assertTrue(observed["api"]["legacy"]["present"])
        self.assertFalse(observed["api"]["current"]["present"])

    def test_invalid_identity_or_daemon_failure_does_not_become_an_empty_slot(self):
        run = Mock()
        for role, support in (("worker", PRODUCT), ("api", "main"), ("api", "a" * 39), ("api", None)):
            with self.subTest(role=role, support=support), self.assertRaisesRegex(Refusal, "candidate_reference_invalid"):
                reference(role, support)
        run.assert_not_called()
        with self.assertRaisesRegex(Refusal, "prepared_tag_inventory_invalid"):
            artifacts.candidate_slots(lambda *args: b"unexpected-daemon-output", PRODUCT)
        with self.assertRaisesRegex(OSError, "daemon unavailable"):
            artifacts.candidate_slots(lambda *args: (_ for _ in ()).throw(OSError("daemon unavailable")), PRODUCT)

    def test_either_occupied_slot_blocks_before_probe_compile_or_base_tag(self):
        originals = {role: {"Image": "sha256:" + letter * 64} for role, letter in (("api", "a"), ("web", "b"))}
        for occupied in ("api", "web"):
            calls = []

            def run(*args, occupied_role=occupied, attempt_calls=calls, **kwargs):
                attempt_calls.append(args)
                if args[:2] == ("image", "ls"):
                    return ("sha256:" + "c" * 64).encode() if (
                        "reference=pyp-facial-photo-0136-" + occupied_role + ":") in args[-1] else b""
                raise AssertionError("effect before both candidate slots checked")

            inspect_image = Mock(return_value={"Config": {}})
            with self.subTest(role=occupied), patch.object(artifacts, "verify_web_base"), \
                    patch.object(artifacts, "probe", side_effect=AssertionError("probe before slot check")) as probe, \
                    patch.object(artifacts, "compile_web") as compile_web, \
                    self.assertRaisesRegex(Refusal, "candidate_tag_occupied"):
                artifacts.build_native(run, inspect_image, originals, PRODUCT)
            probe.assert_not_called()
            compile_web.assert_not_called()
            inspect_image.assert_not_called()
            self.assertTrue(all(call[:2] == ("image", "ls") for call in calls))


if __name__ == "__main__":
    unittest.main()
