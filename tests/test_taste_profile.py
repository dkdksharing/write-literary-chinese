from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid


SCRIPT = Path(__file__).parents[1] / "scripts" / "taste_profile.py"
SPEC = importlib.util.spec_from_file_location("taste_profile", SCRIPT)
assert SPEC and SPEC.loader
taste_profile = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(taste_profile)
ProfileError = taste_profile.ProfileError
TasteProfileStore = taste_profile.TasteProfileStore


def new_id() -> str:
    return str(uuid.uuid4())


def task_id(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"taste-profile-test/{label}"))


class TasteProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "profiles"

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def store(self, profile_id: str | None = None) -> TasteProfileStore:
        return TasteProfileStore(profile_id or new_id(), root=self.root)

    @staticmethod
    def record(
        store: TasteProfileStore,
        *,
        choice: str = "a",
        task: str = "task-1",
        context=None,
        event_id=None,
        language="zh-Hant",
    ):
        return store.record_choice(
            language=language,
            layer="author_voice",
            axis="sentence_rhythm",
            a_value="compressed",
            b_value="expansive",
            choice=choice,
            context=context or {},
            task_id=task_id(task),
            event_id=event_id,
        )

    @staticmethod
    def axis(snapshot, context_key="global"):
        return snapshot["languages"]["zh-Hant"]["layers"]["author_voice"][
            "contexts"
        ][context_key]["axes"]["sentence_rhythm"]

    def test_profiles_are_isolated(self) -> None:
        first, second = self.store(), self.store()
        self.record(first)
        second.initialize()
        self.assertEqual(first.status()["snapshot"]["active_preference_event_count"], 1)
        self.assertEqual(second.status()["snapshot"]["active_preference_event_count"], 0)
        self.assertEqual(second.status()["snapshot"]["languages"], {})

    def test_features_only_rejects_and_never_persists_prose(self) -> None:
        store = self.store()
        with self.assertRaises(ProfileError):
            store.record_choice(
                layer="author_voice",
                language="zh-Hant",
                axis="This is my private draft.",
                a_value="compressed",
                b_value="expansive",
                choice="a",
                context={},
                task_id=task_id("task-1"),
            )
        self.record(store)
        raw = store.events_path.read_text(encoding="utf-8")
        self.assertNotIn("private draft", raw)
        self.assertNotIn("option_text", raw)
        self.assertEqual(json.loads(raw.splitlines()[-1])["payload"]["axis"], "sentence_rhythm")

    def test_event_id_is_idempotent(self) -> None:
        store, event_id = self.store(), new_id()
        first = self.record(store, event_id=event_id)
        second = self.record(store, event_id=event_id)
        self.assertTrue(first["appended"])
        self.assertFalse(second["appended"])
        self.assertEqual(len(store.events_path.read_text(encoding="utf-8").splitlines()), 1)

    def test_undo_appends_and_removes_derived_preference(self) -> None:
        store = self.store()
        choice = self.record(store)
        before = store.events_path.read_text(encoding="utf-8")
        undo_id = new_id()
        result = store.undo(choice["event_id"], event_id=undo_id)
        after = store.events_path.read_text(encoding="utf-8")
        self.assertTrue(result["appended"])
        self.assertTrue(after.startswith(before))
        self.assertEqual(result["snapshot"]["active_preference_event_count"], 0)
        self.assertIn(choice["event_id"], result["snapshot"]["undone_event_ids"])
        self.assertFalse(store.undo(choice["event_id"], event_id=undo_id)["appended"])

    def test_export_import_and_delete(self) -> None:
        source, target = self.store(), self.store()
        for task in ("task-1", "task-2", "task-3"):
            self.record(source, task=task)
        package = source.export_package()
        result = target.import_package(package)
        self.assertGreaterEqual(result["imported_event_count"], 3)
        resolved = target.resolve(language="zh-Hant", layer="author_voice", defaults={"sentence_rhythm": "balanced"})
        self.assertEqual(resolved["resolved"]["sentence_rhythm"]["value"], "compressed")
        self.assertTrue(target.delete(confirm=True)["deleted"])
        self.assertFalse(target.profile_dir.exists())

    def test_contexts_do_not_average_conflicting_preferences(self) -> None:
        store = self.store()
        formal = {"genre": "workplace"}
        personal = {"genre": "memoir"}
        for task in ("formal-1", "formal-2", "formal-3"):
            self.record(store, choice="a", task=task, context=formal)
        for task in ("personal-1", "personal-2", "personal-3"):
            self.record(store, choice="b", task=task, context=personal)
        formal_result = store.resolve(language="zh-Hant", layer="author_voice", context=formal)
        personal_result = store.resolve(language="zh-Hant", layer="author_voice", context=personal)
        unknown = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            context={"genre": "speech"},
            defaults={"sentence_rhythm": "balanced"},
        )
        self.assertEqual(formal_result["resolved"]["sentence_rhythm"]["value"], "compressed")
        self.assertEqual(personal_result["resolved"]["sentence_rhythm"]["value"], "expansive")
        self.assertEqual(unknown["resolved"]["sentence_rhythm"]["source"], "generic_default")

    def test_thresholds_progress_from_learning_to_provisional_to_stable(self) -> None:
        store = self.store()
        first = self.record(store, task="task-1")
        self.assertEqual(self.axis(first["snapshot"])["status"], "learning")
        self.record(store, task="task-1")
        third = self.record(store, task="task-2")
        self.assertEqual(self.axis(third["snapshot"])["status"], "provisional")
        self.record(store, task="task-2")
        self.record(store, task="task-3")
        sixth = self.record(store, task="task-3")
        self.assertEqual(self.axis(sixth["snapshot"])["status"], "stable_in_context")
        self.assertEqual(self.axis(sixth["snapshot"])["confidence"], 1.0)

    def test_skip_has_no_directional_effect(self) -> None:
        store = self.store()
        result = self.record(store, choice="skip")
        self.assertEqual(result["snapshot"]["active_preference_event_count"], 1)
        entry = self.axis(result["snapshot"])
        self.assertEqual(entry["status"], "generic")
        self.assertIsNone(entry["preference"])
        with self.assertRaises(ProfileError):
            store.record_choice(
                layer="author_voice",
                language="zh-Hant",
                axis="sentence_rhythm",
                a_value="compressed",
                b_value="expansive",
                choice="a",
                context={},
                task_id=task_id("task-2"),
                weight=0,
            )

    def test_resolution_precedence_and_sources(self) -> None:
        store = self.store()
        context = {"genre": "essay"}
        store.record_declaration(
            layer="author_voice",
            language="zh-Hant",
            axis="register",
            value="colloquial",
            context=context,
            task_id=task_id("task-1"),
        )
        profile = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            context=context,
            defaults={"register": "neutral"},
        )
        task = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            context=context,
            current_task={"register": "formal"},
        )
        hard = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            context=context,
            hard_truth={"register": "quoted_exact"},
            current_task={"register": "formal"},
        )
        self.assertEqual(profile["resolved"]["register"]["source"], "context_explicit")
        self.assertEqual(task["resolved"]["register"]["precedence"], 2)
        self.assertEqual(hard["resolved"]["register"]["precedence"], 1)
        self.assertEqual(hard["resolved"]["register"]["confidence"], 1.0)

    def test_language_branches_never_cross_fallback(self) -> None:
        store = self.store()
        for task in ("zh-1", "zh-2", "zh-3"):
            self.record(store, task=task, language="zh-Hant")
        english_before = store.resolve(
            language="en",
            layer="author_voice",
            defaults={"sentence_cadence": "balanced"},
        )
        self.assertEqual(english_before["resolved"]["sentence_cadence"]["source"], "generic_default")
        for task in ("en-1", "en-2", "en-3"):
            store.record_choice(
                language="en",
                layer="author_voice",
                axis="sentence_cadence",
                a_value="clipped",
                b_value="periodic",
                choice="b",
                context={},
                task_id=task_id(task),
            )
        snapshot = store.status()["snapshot"]
        self.assertEqual(set(snapshot["languages"]), {"zh-Hant", "en"})
        english_axes = snapshot["languages"]["en"]["layers"]["author_voice"][
            "contexts"
        ]["global"]["axes"]
        self.assertNotIn("sentence_rhythm", english_axes)
        english_after = store.resolve(language="en", layer="author_voice")
        self.assertEqual(english_after["resolved"]["sentence_cadence"]["value"], "periodic")

    def test_registry_rejects_canaries_and_task_labels(self) -> None:
        store = self.store()
        with self.assertRaises(ProfileError):
            store.record_choice(
                language="zh-Hant",
                layer="author_voice",
                axis="draftsecret123",
                a_value="privatecanary42",
                b_value="balanced",
                choice="a",
                context={},
                task_id=task_id("safe"),
            )
        with self.assertRaises(ProfileError):
            store.record_choice(
                language="zh-Hant",
                layer="author_voice",
                axis="density",
                a_value="sparse",
                b_value="lush",
                choice="a",
                context={},
                task_id="myarticle",
            )

    def test_conflicting_declarations_require_recheck(self) -> None:
        store = self.store()
        for task in ("choice-1", "choice-2", "choice-3"):
            store.record_choice(
                language="zh-Hant",
                layer="author_voice",
                axis="register",
                a_value="formal",
                b_value="colloquial",
                choice="a",
                context={},
                task_id=task_id(task),
            )
        for value, task in (("formal", "decl-1"), ("colloquial", "decl-2")):
            store.record_declaration(
                language="zh-Hant",
                layer="author_voice",
                axis="register",
                value=value,
                context={},
                task_id=task_id(task),
            )
        fallback = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            defaults={"register": "neutral"},
        )
        self.assertEqual(fallback["resolved"]["register"]["source"], "generic_default")
        self.assertEqual(fallback["needs_recheck"][0]["reason"], "conflicting_declarations")
        current = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            current_task={"register": "formal"},
        )
        self.assertEqual(current["resolved"]["register"]["source"], "current_task")
        self.assertTrue(current["needs_recheck"])

    def test_evenly_conflicting_choices_are_not_auto_applied(self) -> None:
        store = self.store()
        for index in range(3):
            self.record(store, choice="a", task=f"a-{index}")
            self.record(store, choice="b", task=f"b-{index}")
        snapshot = store.status()["snapshot"]
        entry = self.axis(snapshot)
        self.assertEqual(entry["status"], "learning")
        self.assertEqual(entry["confidence"], 0.5)
        self.assertTrue(entry["needs_recheck"])
        resolved = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            defaults={"sentence_rhythm": "balanced"},
        )
        self.assertEqual(resolved["resolved"]["sentence_rhythm"]["source"], "generic_default")
        self.assertEqual(resolved["needs_recheck"][0]["reason"], "conflicting_choices")

        store.record_declaration(
            language="zh-Hant",
            layer="author_voice",
            axis="sentence_rhythm",
            value="compressed",
            context={},
            task_id=task_id("explicit-after-choice-conflict"),
        )
        explicit = store.resolve(
            language="zh-Hant",
            layer="author_voice",
            defaults={"sentence_rhythm": "balanced"},
        )
        self.assertEqual(explicit["resolved"]["sentence_rhythm"]["source"], "context_explicit")
        self.assertEqual(explicit["resolved"]["sentence_rhythm"]["value"], "compressed")
        self.assertTrue(explicit["needs_recheck"])

    def test_symlinked_profile_components_are_rejected(self) -> None:
        self.root.mkdir(parents=True)
        outside = Path(self.temporary.name) / "outside"
        outside.mkdir()
        profile_id = new_id()
        (self.root / profile_id).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ProfileError):
            TasteProfileStore(profile_id, root=self.root).initialize()

        safe = self.store()
        safe.initialize()
        safe.events_path.unlink()
        safe.events_path.symlink_to(Path(self.temporary.name) / "outside-events")
        with self.assertRaises(ProfileError):
            safe.status()

        linked_root = Path(self.temporary.name) / "linked-root"
        linked_root.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ProfileError):
            TasteProfileStore(new_id(), root=linked_root).initialize()

    def test_import_event_limit_rejects_poisoning_batch(self) -> None:
        store = self.store()
        package = {
            "export_schema_version": 1,
            "storage_mode": "features_only",
            "source_profile_id": new_id(),
            "exported_at": "2026-07-13T00:00:00Z",
            "events": [None] * (taste_profile.MAX_IMPORT_EVENTS + 1),
            "snapshot": {},
        }
        with self.assertRaises(ProfileError):
            store.import_package(package)

    def test_import_rejects_date_only_and_naive_event_timestamps(self) -> None:
        source = self.store()
        self.record(source)
        package = source.export_package()
        for invalid in ("2026-07-13", "2026-07-13T12:00:00"):
            candidate = json.loads(json.dumps(package))
            candidate["events"][0]["created_at"] = invalid
            with self.subTest(timestamp=invalid), self.assertRaises(ProfileError):
                self.store().import_package(candidate)

    def test_ten_synthetic_profiles_remain_distinct(self) -> None:
        stores = [self.store() for _ in range(10)]
        event_sets = []
        resolved = []
        for index, store in enumerate(stores):
            choice = "a" if index % 2 == 0 else "b"
            for repetition in range(6):
                self.record(store, choice=choice, task=f"p{index}-t{repetition % 3}")
            events = {
                json.loads(line)["event_id"]
                for line in store.events_path.read_text(encoding="utf-8").splitlines()
            }
            event_sets.append(events)
            result = store.resolve(
                language="zh-Hant",
                layer="author_voice",
                defaults={"sentence_rhythm": "balanced"},
            )
            resolved.append(result["resolved"]["sentence_rhythm"])
        self.assertTrue(all(event_sets[i].isdisjoint(event_sets[j]) for i in range(10) for j in range(i)))
        self.assertTrue(all(item["source"] != "generic_default" for item in resolved))
        self.assertEqual({resolved[i]["value"] for i in range(0, 10, 2)}, {"compressed"})
        self.assertEqual({resolved[i]["value"] for i in range(1, 10, 2)}, {"expansive"})
        summary = stores[0].status()["snapshot"]["profile_summary"]["zh-Hant"]
        self.assertEqual(summary["learning_status"], "stable_in_context")
        self.assertFalse(summary["broad_calibration"]["validated"])

    def test_broad_calibration_counts_only_contexts_with_valid_comparisons(self) -> None:
        store = self.store()
        for index in range(20):
            self.record(store, task=f"valid-{index}")
        self.record(store, choice="skip", task="skip-essay", context={"genre": "essay"})
        self.record(store, choice="skip", task="skip-speech", context={"genre": "speech"})
        summary = store.status()["snapshot"]["profile_summary"]["zh-Hant"]
        self.assertEqual(summary["valid_comparison_count"], 20)
        self.assertEqual(summary["context_count"], 1)
        self.assertFalse(summary["broad_calibration"]["eligible_for_blind_test"])

        self.record(store, task="valid-essay", context={"genre": "essay"})
        self.record(store, task="valid-speech", context={"genre": "speech"})
        summary = store.status()["snapshot"]["profile_summary"]["zh-Hant"]
        self.assertEqual(summary["context_count"], 3)
        self.assertTrue(summary["broad_calibration"]["eligible_for_blind_test"])

    def test_doctor_and_session_only_fallback(self) -> None:
        store = self.store()
        store.initialize()
        self.assertTrue(store.doctor()["healthy"])
        state = {}
        session = TasteProfileStore(new_id(), session_only=True, session_state=state)
        session.initialize()
        result = self.record(session)
        self.assertEqual(result["persistence"], "session_only")
        self.assertIn("command-local", session.status()["notice"])

    def test_cli_outputs_json_and_rejects_non_uuid_profile(self) -> None:
        good = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), "init"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(good.returncode, 0)
        self.assertTrue(uuid.UUID(json.loads(good.stdout)["profile_id"]))
        bad = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), "status", "--profile-id", "../escape"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stderr)["ok"], False)
        self.assertEqual(bad.stdout, "")

        missing_language = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--root",
                str(self.root),
                "resolve",
                "--profile-id",
                new_id(),
                "--layer",
                "author_voice",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(missing_language.returncode, 2)
        self.assertIn("--language", missing_language.stderr)

    def test_every_cli_command_completes_a_lifecycle(self) -> None:
        profile_id, imported_id = new_id(), new_id()
        choice_id, declaration_id, undo_id = new_id(), new_id(), new_id()
        package = Path(self.temporary.name) / "profile-export.json"

        def run(command, *arguments):
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--root", str(self.root), command, *arguments],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            return json.loads(result.stdout)

        run("init", "--profile-id", profile_id)
        run("status", "--profile-id", profile_id)
        run(
            "record-choice",
            "--profile-id", profile_id,
            "--language", "zh-Hant",
            "--layer", "author_voice",
            "--axis", "density",
            "--a-value", "sparse",
            "--b-value", "lush",
            "--choice", "a",
            "--task-id", task_id("cli-task-1"),
            "--event-id", choice_id,
            "--context", "genre=essay",
        )
        run(
            "record-declaration",
            "--profile-id", profile_id,
            "--language", "zh-Hant",
            "--layer", "reader_taste",
            "--axis", "narrative_distance",
            "--value", "intimate",
            "--task-id", task_id("cli-task-1"),
            "--event-id", declaration_id,
        )
        resolved = run(
            "resolve",
            "--profile-id", profile_id,
            "--language", "zh-Hant",
            "--layer", "author_voice",
            "--context", "genre=essay",
            "--default", "density=balanced",
        )
        self.assertIn("precedence", resolved)
        run("rebuild", "--profile-id", profile_id)
        run("export", "--profile-id", profile_id, "--output", str(package))
        run("import", "--profile-id", imported_id, "--input", str(package))
        run("migrate", "--profile-id", profile_id)
        self.assertTrue(run("doctor", "--profile-id", profile_id)["healthy"])
        run(
            "undo",
            "--profile-id", profile_id,
            "--target-event-id", choice_id,
            "--event-id", undo_id,
        )
        self.assertTrue(run("delete", "--profile-id", imported_id, "--yes")["deleted"])


if __name__ == "__main__":
    unittest.main()
