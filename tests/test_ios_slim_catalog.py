"""The catalog of `simulator slim` (`ios_slim_catalog.py`): its shape, the ids that
users' profiles name, and services that have to stay on together.

Data only; no simulator and no fake is involved.
"""
from __future__ import annotations

import re
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from autonom_lib import ios_slim  # noqa: E402
from autonom_lib import ios_slim_catalog as catalog  # noqa: E402

LABEL = re.compile(r"com\.apple\.[A-Za-z0-9._-]+")
ID = re.compile(r"[a-z]+(-[a-z]+)*")

# Profile files in users' projects name these ids. Adding one is fine; renaming or
# dropping one makes such a file invalid, so it has to be a decision.
CATEGORY_IDS = {
    "apple-account", "apple-apps", "apple-intelligence", "app-intents", "calls", "files",
    "focus-and-clock", "games", "health", "home", "icloud-data", "links-and-sign-in",
    "mail-and-messages", "nearby-devices", "personal-data", "photo-analysis", "purchases",
    "push", "restrictions", "safari-data", "search", "sharing", "siri", "store-extras",
    "suggestions", "upkeep", "wallet", "wallpaper", "widgets"}
FEATURE_IDS = {
    "accessory-setup", "ad-attribution", "alarmkit", "app-clips", "authentication-services",
    "calendars", "callkit", "carplay", "contacts", "core-spotlight", "document-picker",
    "family-controls", "finance-kit", "foundation-models", "game-center", "game-controller",
    "group-activities", "healthkit", "homekit", "icloud", "imessage-apps", "in-app-purchase",
    "mapkit", "message-ui", "musickit", "passkit", "photos", "push-notifications", "reminders",
    "sensitive-content", "share-sheet", "shared-with-you", "shazamkit", "sirikit", "translation",
    "tv-provider", "universal-links", "watch-connectivity", "weatherkit", "widgetkit"}

# (service, the one it needs)
NEEDS = [(pair["label"], pair["needs"]) for pair in catalog.PAIRS]

# Without these there is no simulator, or no testing on it.
NEVER_LISTED = {"com.apple.SpringBoard", "com.apple.backboardd", "com.apple.lsd",
                "com.apple.mobile.installd", "com.apple.runningboardd", "com.apple.tccd",
                "com.apple.testmanagerd"}


class ShapeTests(unittest.TestCase):
    def test_categories(self) -> None:
        for item in catalog.CATEGORIES:
            with self.subTest(category=item.get("id")):
                self.assertEqual(set(item), {"id", "name", "summary", "measured_mb", "labels",
                                             "optimized"})
                self.assertRegex(item["id"], ID)
                self.assertTrue(item["name"].strip())
                self.assertTrue(item["summary"].endswith("."))
                self.assertIs(type(item["measured_mb"]), int)
                self.assertGreaterEqual(item["measured_mb"], 0)
                self.assertIs(type(item["optimized"]), bool)
                self.assertTrue(item["labels"])

    def test_features(self) -> None:
        for item in catalog.FEATURES:
            with self.subTest(feature=item.get("id")):
                self.assertEqual(set(item), {"id", "name", "labels"})
                self.assertRegex(item["id"], ID)
                self.assertTrue(item["name"].strip())
                self.assertTrue(item["labels"])
        # Their services stay on in every preset, so `need` has nothing to add. The id is
        # there because an app that shows a map asks for it.
        self.assertEqual([item["id"] for item in catalog.FEATURES
                          if not ios_slim.feature_labels(item["id"])], ["mapkit"])

    def test_labels_are_sorted_and_look_like_labels(self) -> None:
        for item in (*catalog.CATEGORIES, *catalog.FEATURES):
            with self.subTest(item=item["id"]):
                self.assertEqual(item["labels"], sorted(set(item["labels"])))
        for label in (*ios_slim.CATALOG_LABELS, *catalog.PROTECTED):
            self.assertTrue(LABEL.fullmatch(label), label)

    def test_ids_are_unique_and_no_category_is_called_like_a_feature(self) -> None:
        # `ids=` of enable and disable takes both, so one id must not mean two things
        ids = Counter(item["id"] for item in (*catalog.CATEGORIES, *catalog.FEATURES))
        self.assertEqual([item for item, count in ids.items() if count > 1], [])

    def test_the_ids_that_profiles_name_are_there(self) -> None:
        self.assertEqual(set(ios_slim.CATEGORY_BY_ID), CATEGORY_IDS)
        self.assertEqual(set(ios_slim.FEATURE_BY_ID), FEATURE_IDS)

    def test_every_label_is_in_one_category(self) -> None:
        labels = Counter(label for item in catalog.CATEGORIES for label in item["labels"])
        self.assertEqual([label for label, count in labels.items() if count > 1], [])

    def test_protected_services_have_a_reason_and_no_category(self) -> None:
        self.assertEqual(ios_slim.PROTECTED_LABELS, set(catalog.PROTECTED))
        self.assertTrue(catalog.PROTECTED)
        self.assertTrue(all(reason.strip() for reason in catalog.PROTECTED.values()))
        listed = {label for item in catalog.CATEGORIES for label in item["labels"]}
        self.assertFalse(listed & ios_slim.PROTECTED_LABELS)
        self.assertFalse(listed & NEVER_LISTED)

    def test_features_name_only_services_of_the_catalog(self) -> None:
        known = ios_slim.CATALOG_LABELS | ios_slim.PROTECTED_LABELS
        for item in catalog.FEATURES:
            with self.subTest(feature=item["id"]):
                self.assertLessEqual(set(item["labels"]), known)

    def test_measured_on_names_a_runtime(self) -> None:
        self.assertRegex(catalog.MEASURED_ON, r"^iOS \d+\.\d+$")


class CoreTests(unittest.TestCase):
    def test_core_services_are_in_the_catalog_with_a_reason(self) -> None:
        self.assertEqual(set(ios_slim.CORE_KEEP),
                         {"com.apple.assetsd", "com.apple.swcd", "com.apple.apsd"})
        self.assertLessEqual(set(ios_slim.CORE_KEEP), ios_slim.CATALOG_LABELS)
        self.assertTrue(all(ios_slim.CORE_KEEP.values()))

    def test_no_category_of_the_default_preset_holds_a_core_service(self) -> None:
        # `resolve` would keep it on anyway; the category would then never be off whole
        for item in catalog.CATEGORIES:
            if item["optimized"]:
                with self.subTest(category=item["id"]):
                    self.assertFalse(set(item["labels"]) & set(ios_slim.CORE_KEEP))

    def test_each_preset_goes_further_than_the_one_before(self) -> None:
        stock, optimized, minimal = (ios_slim.resolve({"preset": name})
                                     for name in ("stock", "optimized", "minimal"))
        self.assertLess(stock, optimized)
        self.assertLess(optimized, minimal)


class TogetherTests(unittest.TestCase):
    def test_pairs(self) -> None:
        self.assertEqual(NEEDS, sorted(set(NEEDS)))
        self.assertTrue(NEEDS)
        for pair in catalog.PAIRS:
            with self.subTest(pair=pair.get("label")):
                self.assertEqual(set(pair), {"label", "needs", "effect"})
                self.assertLessEqual({pair["label"], pair["needs"]}, ios_slim.CATALOG_LABELS)
                self.assertTrue(pair["effect"].strip())

    def test_only_one_side_of_a_pair_being_off_is_a_split(self) -> None:
        for pair in catalog.PAIRS:
            with self.subTest(pair=pair["label"]):
                self.assertEqual(ios_slim.split_pairs({pair["needs"]}), [pair])
                self.assertEqual(ios_slim.split_pairs({pair["label"]}), [])
                self.assertEqual(ios_slim.split_pairs({pair["label"], pair["needs"]}), [])
        self.assertEqual(ios_slim.split_pairs(()), [])

    def test_a_service_shares_its_category_with_the_one_it_needs(self) -> None:
        for service, needed in NEEDS:
            with self.subTest(service=service):
                holders = [item["id"] for item in catalog.CATEGORIES
                           if service in item["labels"]]
                self.assertEqual(len(holders), 1)
                self.assertIn(needed, ios_slim.category_labels(holders[0]))

    def test_no_feature_keeps_one_on_without_the_one_it_needs(self) -> None:
        for preset in ("optimized", "minimal"):
            for feature in ios_slim.FEATURE_BY_ID:
                off = ios_slim.resolve({"preset": preset, "need": [feature]})
                for service, needed in NEEDS:
                    with self.subTest(preset=preset, feature=feature, service=service):
                        self.assertFalse(service not in off and needed in off)


if __name__ == "__main__":
    unittest.main()
