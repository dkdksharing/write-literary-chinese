#!/usr/bin/env python3
"""Local, features-only preference state for write-literary-chinese.

The event log is the source of truth.  ``snapshots/current.v1.json`` is a
derived cache and can always be rebuilt.  No command accepts option prose or
draft text; persisted strings are deliberately limited to short feature IDs.

Disk writes are serialized with ``fcntl.flock`` (the supported runtime is
macOS/POSIX), fsynced, and snapshots are replaced atomically.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import uuid
from typing import Any, Iterable, Mapping, MutableMapping, Optional


SCHEMA_VERSION = 1
AXIS_SCHEMA_VERSION = 1
LAYERS = ("reader_taste", "author_voice", "task_voice")
CHOICES = ("a", "b", "skip")
TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,63}$")
DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
CONTEXT_LIMIT = 8
MAX_IMPORT_EVENTS = 2_000
FILE_MODE = 0o600
DIR_MODE = 0o700
NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)

ZH_AXES = {
    "density": {"sparse", "balanced", "lush"},
    "sentence_rhythm": {"compressed", "balanced", "expansive"},
    "register": {"colloquial", "neutral", "formal", "classical_tinted", "quoted_exact"},
    "narrative_distance": {"intimate", "balanced", "detached"},
    "directness": {"oblique", "balanced", "explicit"},
    "imagery": {"concrete", "balanced", "abstract"},
    "emotional_temperature": {"cool", "warm", "intense"},
    "structure": {"linear", "associative", "fragmentary"},
    "humor": {"dry", "warm", "playful"},
    "ending_closure": {"open", "resonant", "resolved"},
    "explanation_level": {"restrained", "balanced", "explicit"},
    "allusion_density": {"none", "light", "dense"},
}
YUE_AXES = {
    **ZH_AXES,
    "cantonese_marking": {"light", "moderate", "strong"},
}
EN_AXES = {
    "sentence_cadence": {"clipped", "balanced", "periodic"},
    "lexical_register": {"plain", "neutral", "elevated", "quoted_exact"},
    "narrative_distance": {"intimate", "balanced", "detached"},
    "directness": {"oblique", "balanced", "explicit"},
    "imagery": {"concrete", "balanced", "abstract"},
    "emotional_temperature": {"cool", "warm", "intense"},
    "structure": {"linear", "associative", "fragmentary"},
    "humor": {"dry", "warm", "playful"},
    "ending_closure": {"open", "resonant", "resolved"},
    "explanation_level": {"restrained", "balanced", "explicit"},
}
AXIS_REGISTRY = {
    "zh-Hant": ZH_AXES,
    "zh-HK": {**ZH_AXES, "regional_marking": {"light", "moderate", "strong"}},
    "yue": YUE_AXES,
    "en": EN_AXES,
}
CONTEXT_REGISTRY = {
    "genre": {
        "essay", "memoir", "fiction", "poetry", "speech", "letter", "review",
        "commentary", "social_post", "workplace", "functional", "translation",
    },
    "audience_relation": {
        "private", "public", "professional", "family", "peer", "supervisor",
        "client", "intimate", "general", "specialist",
    },
    "channel": {"long_form", "short_form", "spoken", "print", "digital", "message"},
    "stakes": {"low", "medium", "high"},
    "region": {"taiwan", "hong_kong", "mainland", "overseas", "global"},
    "purpose": {
        "inform", "narrate", "persuade", "explain", "request", "refuse",
        "report", "reflect", "entertain", "commemorate",
    },
}
SOURCE_WEIGHTS = {
    "explicit_choice": 1.0,
    "manual_confirmed_edit": 0.8,
    "explicit_declaration": 1.2,
    "advanced_annotated": 1.2,
}
SESSION_NOTICE = (
    "CLI session-only state is command-local and not permanent; only an embedded caller "
    "that reuses session_state retains it for that caller session."
)


class ProfileError(ValueError):
    """A safe, user-facing profile error."""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def _canonical_uuid(value: str, label: str) -> str:
    try:
        parsed = uuid.UUID(value)
    except (AttributeError, TypeError, ValueError) as exc:
        raise ProfileError(f"{label} must be a canonical UUID") from exc
    canonical = str(parsed)
    if value != canonical:
        raise ProfileError(f"{label} must be a lowercase canonical UUID")
    return canonical


def _token(value: str, label: str) -> str:
    if not isinstance(value, str) or not TOKEN_RE.fullmatch(value):
        raise ProfileError(
            f"{label} must be a 1-64 character feature ID; prose is not accepted"
        )
    return value


def _layer(value: str) -> str:
    if value not in LAYERS:
        raise ProfileError(f"layer must be one of: {', '.join(LAYERS)}")
    return value


def _language(value: str) -> str:
    if value not in AXIS_REGISTRY:
        raise ProfileError(f"language must be one of: {', '.join(AXIS_REGISTRY)}")
    return value


def _axis_value(language: str, axis: str, value: str) -> tuple[str, str]:
    language = _language(language)
    if axis not in AXIS_REGISTRY[language]:
        raise ProfileError(
            f"axis is not in the {language} axis registry v{AXIS_SCHEMA_VERSION}"
        )
    if value not in AXIS_REGISTRY[language][axis]:
        raise ProfileError(f"value is not allowed for {language}/{axis}")
    return axis, value


def _context(value: Optional[Mapping[str, str]]) -> dict[str, str]:
    result = dict(value or {})
    if len(result) > CONTEXT_LIMIT:
        raise ProfileError(f"context may contain at most {CONTEXT_LIMIT} features")
    normalized = {}
    for key, item in sorted(result.items()):
        if key not in CONTEXT_REGISTRY:
            raise ProfileError(f"unknown context key: {key}")
        if item not in CONTEXT_REGISTRY[key]:
            raise ProfileError(f"unknown value for context {key}: {item}")
        normalized[key] = item
    return normalized


def _feature_map(value: Optional[Mapping[str, str]], label: str, language: str) -> dict[str, str]:
    normalized = {}
    for key, item in sorted(dict(value or {}).items()):
        try:
            axis, feature = _axis_value(language, key, item)
        except ProfileError as exc:
            raise ProfileError(f"invalid {label}: {exc}") from exc
        normalized[axis] = feature
    return normalized


def _context_key(context: Mapping[str, str]) -> str:
    return "global" if not context else json.dumps(context, sort_keys=True, separators=(",", ":"))


def _lexists(path: Path) -> bool:
    return os.path.lexists(path)


def _is_symlink(path: Path) -> bool:
    return _lexists(path) and stat.S_ISLNK(os.lstat(path).st_mode)


def _read_json_nofollow(path: Path) -> Any:
    fd = os.open(path, os.O_RDONLY | NOFOLLOW)
    with os.fdopen(fd, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _parse_timestamp(value: str) -> None:
    if not isinstance(value, str) or not DATETIME_RE.fullmatch(value):
        raise ProfileError("timestamp must be an RFC 3339 date-time with timezone")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProfileError("timestamp must be an RFC 3339 date-time with timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ProfileError("timestamp must be an RFC 3339 date-time with timezone")


def _source_weight(source: str, supplied: Optional[float]) -> float:
    if source not in SOURCE_WEIGHTS:
        raise ProfileError("unsupported preference source")
    expected = SOURCE_WEIGHTS[source]
    if supplied is not None:
        if isinstance(supplied, bool):
            raise ProfileError("weight must be numeric")
        try:
            actual = float(supplied)
        except (TypeError, ValueError) as exc:
            raise ProfileError("weight must be numeric") from exc
        if actual != expected:
            raise ProfileError(f"{source} has fixed weight {expected}")
    return expected


def _semantic_event(event: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in event.items() if key != "created_at"}


def _validate_event(event: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(event, Mapping):
        raise ProfileError("each event must be an object")
    expected = {
        "schema_version",
        "axis_schema_version",
        "event_id",
        "event_type",
        "created_at",
        "language",
        "payload",
    }
    if set(event) != expected:
        raise ProfileError("event contains missing or unsupported fields")
    if event["schema_version"] != SCHEMA_VERSION:
        raise ProfileError("unsupported event schema version")
    if event["axis_schema_version"] != AXIS_SCHEMA_VERSION:
        raise ProfileError("unsupported axis registry version")
    event_id = _canonical_uuid(event["event_id"], "event_id")
    language = _language(event["language"])
    _parse_timestamp(event["created_at"])
    event_type = event["event_type"]
    payload = event["payload"]
    if not isinstance(payload, Mapping):
        raise ProfileError("event payload must be an object")

    normalized: dict[str, Any]
    if event_type == "choice_recorded":
        fields = {
            "layer",
            "axis",
            "a_value",
            "b_value",
            "choice",
            "chosen_value",
            "context",
            "task_id",
            "weight",
            "source",
        }
        if set(payload) != fields:
            raise ProfileError("invalid choice_recorded payload fields")
        layer = _layer(payload["layer"])
        axis, a_value = _axis_value(language, payload["axis"], payload["a_value"])
        _, b_value = _axis_value(language, axis, payload["b_value"])
        if a_value == b_value:
            raise ProfileError("a_value and b_value must differ")
        choice = payload["choice"]
        if choice not in CHOICES:
            raise ProfileError("choice must be a, b, or skip")
        chosen_value = None if choice == "skip" else (a_value if choice == "a" else b_value)
        if payload["chosen_value"] != chosen_value:
            raise ProfileError("chosen_value does not match choice")
        source = payload["source"]
        if source not in ("explicit_choice", "manual_confirmed_edit"):
            raise ProfileError("invalid choice source")
        weight = _source_weight(source, payload["weight"])
        if choice == "skip" and weight != 1.0:
            raise ProfileError("skip is only valid for an explicit choice")
        normalized = {
            "layer": layer,
            "axis": axis,
            "a_value": a_value,
            "b_value": b_value,
            "choice": choice,
            "chosen_value": chosen_value,
            "context": _context(payload["context"]),
            "task_id": _canonical_uuid(payload["task_id"], "task_id"),
            "weight": weight,
            "source": source,
        }
    elif event_type == "declaration_recorded":
        fields = {"layer", "axis", "value", "context", "task_id", "weight", "source"}
        if set(payload) != fields:
            raise ProfileError("invalid declaration_recorded payload fields")
        source = payload["source"]
        if source not in ("explicit_declaration", "manual_confirmed_edit", "advanced_annotated"):
            raise ProfileError("invalid declaration source")
        axis, value = _axis_value(language, payload["axis"], payload["value"])
        normalized = {
            "layer": _layer(payload["layer"]),
            "axis": axis,
            "value": value,
            "context": _context(payload["context"]),
            "task_id": _canonical_uuid(payload["task_id"], "task_id"),
            "weight": _source_weight(source, payload["weight"]),
            "source": source,
        }
    elif event_type == "event_undone":
        if set(payload) != {"target_event_id"}:
            raise ProfileError("invalid event_undone payload")
        normalized = {
            "target_event_id": _canonical_uuid(payload["target_event_id"], "target_event_id")
        }
    else:
        raise ProfileError(f"unsupported event type: {event_type}")

    return {
        "schema_version": SCHEMA_VERSION,
        "axis_schema_version": AXIS_SCHEMA_VERSION,
        "event_id": event_id,
        "event_type": event_type,
        "created_at": event["created_at"],
        "language": language,
        "payload": normalized,
    }


def _new_event(
    event_type: str,
    payload: Mapping[str, Any],
    event_id: Optional[str],
    language: str,
) -> dict[str, Any]:
    candidate = {
        "schema_version": SCHEMA_VERSION,
        "axis_schema_version": AXIS_SCHEMA_VERSION,
        "event_id": _canonical_uuid(event_id, "event_id") if event_id else str(uuid.uuid4()),
        "event_type": event_type,
        "created_at": _now(),
        "language": _language(language),
        "payload": dict(payload),
    }
    return _validate_event(candidate)


def _axis_summary(entry: MutableMapping[str, Any]) -> None:
    values = entry["values"]
    total_weight = sum(item["weight"] for item in values.values())
    total_count = sum(item["count"] for item in values.values())
    all_tasks = set().union(*(set(item["task_ids"]) for item in values.values())) if values else set()
    if not values:
        entry.update(
            {
                "preference": None,
                "confidence": 0.0,
                "status": "generic",
                "comparison_count": 0,
                "needs_recheck": False,
            }
        )
        return
    winner, winner_data = sorted(
        values.items(), key=lambda item: (-item[1]["weight"], -item[1]["count"], item[0])
    )[0]
    confidence = winner_data["weight"] / total_weight if total_weight else 0.0
    needs_recheck = len(values) > 1 and confidence < 0.8
    if total_count >= 6 and len(all_tasks) >= 3 and confidence >= 0.8:
        status = "stable_in_context"
    elif (
        winner_data["count"] >= 3
        and len(winner_data["task_ids"]) >= 2
        and confidence >= 0.8
    ):
        status = "provisional"
    else:
        status = "learning"
    entry.update(
        {
            "preference": winner,
            "confidence": round(confidence, 6),
            "status": status,
            "comparison_count": total_count,
            "needs_recheck": needs_recheck,
        }
    )
    for data in values.values():
        data["weight"] = round(data["weight"], 6)
        data["task_ids"] = sorted(data["task_ids"])


def _declaration_summary(entry: MutableMapping[str, Any]) -> None:
    declarations = entry.pop("_declarations")
    if not declarations:
        entry["declaration"] = None
        return
    total_weight = sum(item["weight"] for item in declarations.values())
    for data in declarations.values():
        data["weight"] = round(data["weight"], 6)
        data["task_ids"] = sorted(data["task_ids"])
        data["event_ids"] = sorted(data["event_ids"])
        data["sources"] = sorted(data["sources"])
    winner, winner_data = sorted(
        declarations.items(), key=lambda item: (-item[1]["weight"], -item[1]["count"], item[0])
    )[0]
    conflict = len(declarations) > 1
    entry["declaration"] = {
        "status": "needs_recheck" if conflict else "confirmed",
        "value": None if conflict else winner,
        "leading_value": winner,
        "confidence": round(winner_data["weight"] / total_weight, 6),
        "values": declarations,
    }


def _reduce_events(profile_id: str, events: Iterable[Mapping[str, Any]], persistence: str) -> dict[str, Any]:
    normalized = [_validate_event(event) for event in events]
    ids: dict[str, dict[str, Any]] = {}
    for event in normalized:
        if event["event_id"] in ids:
            raise ProfileError(f"duplicate event_id: {event['event_id']}")
        ids[event["event_id"]] = event
    undone = {
        event["payload"]["target_event_id"]
        for event in normalized
        if event["event_type"] == "event_undone"
    }
    for target in undone:
        if target not in ids:
            raise ProfileError(f"undo target does not exist: {target}")
        if ids[target]["event_type"] not in ("choice_recorded", "declaration_recorded"):
            raise ProfileError("only preference events can be undone")
    for event in normalized:
        if event["event_type"] == "event_undone":
            target = ids[event["payload"]["target_event_id"]]
            if event["language"] != target["language"]:
                raise ProfileError("undo language must match its target event")
    languages: dict[str, Any] = {}

    for event in normalized:
        if event["event_id"] in undone or event["event_type"] not in (
            "choice_recorded",
            "declaration_recorded",
        ):
            continue
        payload = event["payload"]
        language = languages.setdefault(
            event["language"],
            {"axis_schema_version": AXIS_SCHEMA_VERSION, "layers": {layer: {"contexts": {}} for layer in LAYERS}},
        )
        key = _context_key(payload["context"])
        bucket = language["layers"][payload["layer"]]["contexts"].setdefault(
            key, {"context": payload["context"], "axes": {}}
        )
        axis = bucket["axes"].setdefault(
            payload["axis"], {"values": {}, "_declarations": {}}
        )
        if event["event_type"] == "declaration_recorded":
            declaration = axis["_declarations"].setdefault(
                payload["value"],
                {"weight": 0.0, "count": 0, "task_ids": set(), "event_ids": set(), "sources": set()},
            )
            declaration["weight"] += payload["weight"]
            declaration["count"] += 1
            declaration["task_ids"].add(payload["task_id"])
            declaration["event_ids"].add(event["event_id"])
            declaration["sources"].add(payload["source"])
        elif payload["choice"] != "skip":
            choice = axis["values"].setdefault(
                payload["chosen_value"], {"weight": 0.0, "count": 0, "task_ids": set()}
            )
            choice["weight"] += payload["weight"]
            choice["count"] += 1
            choice["task_ids"].add(payload["task_id"])

    profile_summary = {}
    for language_name, language in languages.items():
        status_counts = {"generic": 0, "learning": 0, "provisional": 0, "stable_in_context": 0}
        comparison_count = 0
        context_keys = set()
        for layer in language["layers"].values():
            for context_key, bucket in layer["contexts"].items():
                has_valid_comparison = False
                for entry in bucket["axes"].values():
                    _axis_summary(entry)
                    _declaration_summary(entry)
                    status_counts[entry["status"]] += 1
                    comparison_count += entry["comparison_count"]
                    has_valid_comparison = has_valid_comparison or entry["comparison_count"] > 0
                if has_valid_comparison:
                    context_keys.add(context_key)
        if status_counts["stable_in_context"]:
            learning_status = "stable_in_context"
        elif status_counts["provisional"]:
            learning_status = "provisional"
        elif comparison_count:
            learning_status = "learning"
        else:
            learning_status = "generic"
        profile_summary[language_name] = {
            "learning_status": learning_status,
            "axis_status_counts": status_counts,
            "valid_comparison_count": comparison_count,
            "context_count": len(context_keys),
            "broad_calibration": {
                "eligible_for_blind_test": comparison_count >= 20 and len(context_keys) >= 3,
                "validated": False,
                "requires_held_out_validation": True,
            },
        }

    updated_at = normalized[-1]["created_at"] if normalized else None
    active_count = sum(
        1
        for event in normalized
        if event["event_id"] not in undone and event["event_type"] in (
            "choice_recorded",
            "declaration_recorded",
        )
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "axis_schema_version": AXIS_SCHEMA_VERSION,
        "profile_id": profile_id,
        "persistence": persistence,
        "storage_mode": "features_only",
        "updated_at": updated_at,
        "total_event_count": len(normalized),
        "active_preference_event_count": active_count,
        "undone_event_ids": sorted(undone),
        "languages": languages,
        "profile_summary": profile_summary,
    }


class TasteProfileStore:
    """Append-only profile store with an optional caller-owned session backend."""

    def __init__(
        self,
        profile_id: str,
        *,
        root: Optional[Path | str] = None,
        session_only: bool = False,
        session_state: Optional[MutableMapping[str, Any]] = None,
    ) -> None:
        self.profile_id = _canonical_uuid(profile_id, "profile_id")
        codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
        configured_root = (
            Path(root).expanduser()
            if root
            else codex_home / "user-data" / "write-literary-chinese" / "profiles"
        )
        self.root = configured_root.absolute()
        self.session_only = session_only
        self.persistence = "session_only" if session_only else "persistent"
        self._sessions = session_state if session_state is not None else {}
        self.profile_dir = self.root / self.profile_id
        if self.profile_dir.parent != self.root:
            raise ProfileError("profile path escaped the configured profiles root")
        self.manifest_path = self.profile_dir / "manifest.json"
        self.events_path = self.profile_dir / "events.v1.jsonl"
        self.snapshot_path = self.profile_dir / "snapshots" / "current.v1.json"
        self.lock_path = self.profile_dir / ".profile.lock"

    def _assert_safe_layout(self) -> None:
        paths = (
            (self.root, "directory"),
            (self.profile_dir, "directory"),
            (self.snapshot_path.parent, "directory"),
            (self.manifest_path, "file"),
            (self.events_path, "file"),
            (self.snapshot_path, "file"),
            (self.lock_path, "file"),
        )
        if _is_symlink(self.root):
            raise ProfileError("profiles root must not be a symlink")
        if _lexists(self.root) and not stat.S_ISDIR(os.lstat(self.root).st_mode):
            raise ProfileError("profiles root must be a directory")
        resolved_root = self.root.resolve(strict=False)
        for path, expected_kind in paths[1:]:
            if _is_symlink(path):
                raise ProfileError(f"profile component must not be a symlink: {path.name}")
            try:
                path.resolve(strict=False).relative_to(resolved_root)
            except ValueError as exc:
                raise ProfileError("profile component escaped the configured root") from exc
            if _lexists(path):
                mode = os.lstat(path).st_mode
                valid = stat.S_ISDIR(mode) if expected_kind == "directory" else stat.S_ISREG(mode)
                if not valid:
                    raise ProfileError(f"unexpected profile component type: {path.name}")

    def _memory(self) -> MutableMapping[str, Any]:
        if self.profile_id not in self._sessions:
            raise ProfileError("session profile is not initialized")
        state = self._sessions[self.profile_id]
        if not isinstance(state, MutableMapping):
            raise ProfileError("invalid caller-owned session state")
        return state

    @contextlib.contextmanager
    def _locked(self):
        if self.session_only:
            yield
            return
        self._assert_safe_layout()
        self.root.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
        os.chmod(self.root, DIR_MODE)
        self.profile_dir.mkdir(mode=DIR_MODE, exist_ok=True)
        os.chmod(self.profile_dir, DIR_MODE)
        self._assert_safe_layout()
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR | NOFOLLOW, FILE_MODE)
        os.chmod(self.lock_path, FILE_MODE)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    @staticmethod
    def _atomic_json(path: Path, value: Mapping[str, Any], *, secure_parent: bool = True) -> None:
        path.parent.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
        if secure_parent:
            os.chmod(path.parent, DIR_MODE)
        temporary = path.with_name(f".{path.name}.tmp-{uuid.uuid4()}")
        try:
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | NOFOLLOW, FILE_MODE)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            os.chmod(path, FILE_MODE)
            directory_fd = os.open(path.parent, os.O_RDONLY | NOFOLLOW)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if temporary.exists():
                temporary.unlink()

    def _manifest(self) -> dict[str, Any]:
        if self.session_only:
            return dict(self._memory()["manifest"])
        self._assert_safe_layout()
        if not self.manifest_path.exists():
            raise ProfileError("profile is not initialized")
        value = _read_json_nofollow(self.manifest_path)
        if value.get("profile_id") != self.profile_id:
            raise ProfileError("manifest profile_id mismatch")
        if value.get("storage_mode") != "features_only":
            raise ProfileError("unsupported storage mode")
        if value.get("schema_version") != SCHEMA_VERSION:
            raise ProfileError("profile requires migration or a newer runtime")
        if value.get("axis_schema_version") != AXIS_SCHEMA_VERSION:
            raise ProfileError("profile uses an unsupported axis registry version")
        return value

    def _events(self) -> list[dict[str, Any]]:
        if self.session_only:
            return [_validate_event(event) for event in self._memory()["events"]]
        self._manifest()
        if not self.events_path.exists():
            return []
        result = []
        fd = os.open(self.events_path, os.O_RDONLY | NOFOLLOW)
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    result.append(_validate_event(json.loads(line)))
                except (json.JSONDecodeError, ProfileError) as exc:
                    raise ProfileError(f"invalid event at line {line_number}: {exc}") from exc
        return result

    def _write_snapshot(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        snapshot = _reduce_events(self.profile_id, events, self.persistence)
        if self.session_only:
            self._memory()["snapshot"] = snapshot
        else:
            self._assert_safe_layout()
            self._atomic_json(self.snapshot_path, snapshot)
            self._assert_safe_layout()
        return snapshot

    def _append(self, event: dict[str, Any]) -> tuple[dict[str, Any], bool, list[dict[str, Any]]]:
        event = _validate_event(event)
        events = self._events()
        for existing in events:
            if existing["event_id"] != event["event_id"]:
                continue
            if _semantic_event(existing) != _semantic_event(event):
                raise ProfileError("event_id already exists with different content")
            return existing, False, events
        if self.session_only:
            self._memory()["events"].append(event)
        else:
            fd = os.open(self.events_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | NOFOLLOW, FILE_MODE)
            try:
                os.chmod(self.events_path, FILE_MODE)
                data = (json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
                os.write(fd, data)
                os.fsync(fd)
            finally:
                os.close(fd)
        events.append(event)
        return event, True, events

    def _commit(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._locked():
            stored, appended, events = self._append(event)
            snapshot = (
                self._write_snapshot(events)
                if appended
                else _reduce_events(self.profile_id, events, self.persistence)
            )
        return {
            "profile_id": self.profile_id,
            "event_id": stored["event_id"],
            "appended": appended,
            "persistence": self.persistence,
            "snapshot": snapshot,
        }

    def initialize(self) -> dict[str, Any]:
        with self._locked():
            if self.session_only and self.profile_id in self._sessions:
                return self.status()
            if not self.session_only and self.manifest_path.exists():
                return self.status()
            created_at = _now()
            manifest = {
                "schema_version": SCHEMA_VERSION,
                "axis_schema_version": AXIS_SCHEMA_VERSION,
                "profile_id": self.profile_id,
                "storage_mode": "features_only",
                "created_at": created_at,
            }
            if self.session_only:
                self._sessions[self.profile_id] = {"manifest": manifest, "events": [], "snapshot": None}
            else:
                self._atomic_json(self.manifest_path, manifest)
                fd = os.open(
                    self.events_path,
                    os.O_CREAT | os.O_APPEND | os.O_WRONLY | NOFOLLOW,
                    FILE_MODE,
                )
                os.close(fd)
                os.chmod(self.events_path, FILE_MODE)
            snapshot = self._write_snapshot([])
            return {
                "profile_id": self.profile_id,
                "persistence": self.persistence,
                "storage_mode": "features_only",
                "notice": SESSION_NOTICE if self.session_only else None,
                "snapshot": snapshot,
            }

    def status(self) -> dict[str, Any]:
        manifest = self._manifest()
        events = self._events()
        snapshot = _reduce_events(self.profile_id, events, self.persistence)
        return {
            "profile_id": self.profile_id,
            "persistence": self.persistence,
            "storage_mode": manifest["storage_mode"],
            "notice": SESSION_NOTICE if self.session_only else None,
            "snapshot": snapshot,
        }

    def record_choice(
        self,
        *,
        layer: str,
        axis: str,
        a_value: str,
        b_value: str,
        choice: str,
        context: Optional[Mapping[str, str]],
        task_id: str,
        language: str,
        event_id: Optional[str] = None,
        source: str = "explicit_choice",
        weight: Optional[float] = None,
    ) -> dict[str, Any]:
        self.initialize()
        normalized_choice = "skip" if choice == "no_preference" else choice
        if normalized_choice not in CHOICES:
            raise ProfileError("choice must be a, b, skip, or no_preference")
        language = _language(language)
        axis, a_value = _axis_value(language, axis, a_value)
        _, b_value = _axis_value(language, axis, b_value)
        actual_weight = _source_weight(source, weight)
        if normalized_choice == "skip" and source != "explicit_choice":
            raise ProfileError("skip is only valid for an explicit choice")
        payload = {
            "layer": _layer(layer),
            "axis": axis,
            "a_value": a_value,
            "b_value": b_value,
            "choice": normalized_choice,
            "chosen_value": None if normalized_choice == "skip" else (a_value if normalized_choice == "a" else b_value),
            "context": _context(context),
            "task_id": _canonical_uuid(task_id, "task_id"),
            "weight": actual_weight,
            "source": source,
        }
        event = _new_event("choice_recorded", payload, event_id, language)
        return self._commit(event)

    def record_declaration(
        self,
        *,
        layer: str,
        axis: str,
        value: str,
        context: Optional[Mapping[str, str]],
        task_id: str,
        language: str,
        event_id: Optional[str] = None,
        source: str = "explicit_declaration",
        weight: Optional[float] = None,
    ) -> dict[str, Any]:
        self.initialize()
        language = _language(language)
        axis, value = _axis_value(language, axis, value)
        payload = {
            "layer": _layer(layer),
            "axis": axis,
            "value": value,
            "context": _context(context),
            "task_id": _canonical_uuid(task_id, "task_id"),
            "weight": _source_weight(source, weight),
            "source": source,
        }
        event = _new_event("declaration_recorded", payload, event_id, language)
        return self._commit(event)

    def undo(self, target_event_id: str, *, event_id: Optional[str] = None) -> dict[str, Any]:
        target_event_id = _canonical_uuid(target_event_id, "target_event_id")
        with self._locked():
            events = self._events()
            targets = {item["event_id"]: item for item in events}
            prior = targets.get(_canonical_uuid(event_id, "event_id")) if event_id else None
            if prior:
                if prior["event_type"] != "event_undone" or prior["payload"]["target_event_id"] != target_event_id:
                    raise ProfileError("event_id already exists with different content")
                snapshot = _reduce_events(self.profile_id, events, self.persistence)
                return {
                    "profile_id": self.profile_id,
                    "event_id": prior["event_id"],
                    "appended": False,
                    "undid": target_event_id,
                    "persistence": self.persistence,
                    "snapshot": snapshot,
                }
            if target_event_id not in targets:
                raise ProfileError("target event does not exist")
            if targets[target_event_id]["event_type"] not in ("choice_recorded", "declaration_recorded"):
                raise ProfileError("only preference events can be undone")
            already_undone = {
                event["payload"]["target_event_id"]
                for event in events
                if event["event_type"] == "event_undone"
            }
            if target_event_id in already_undone:
                raise ProfileError("target event is already undone")
            event = _new_event(
                "event_undone",
                {"target_event_id": target_event_id},
                event_id,
                targets[target_event_id]["language"],
            )
            stored, appended, events = self._append(event)
            snapshot = self._write_snapshot(events)
        return {
            "profile_id": self.profile_id,
            "event_id": stored["event_id"],
            "appended": appended,
            "undid": target_event_id,
            "persistence": self.persistence,
            "snapshot": snapshot,
        }

    def rebuild(self) -> dict[str, Any]:
        with self._locked():
            events = self._events()
            snapshot = self._write_snapshot(events)
        return {"profile_id": self.profile_id, "persistence": self.persistence, "snapshot": snapshot}

    @staticmethod
    def _axis_entry(language_data: Mapping[str, Any], layer: str, key: str, axis: str) -> Optional[Mapping[str, Any]]:
        bucket = language_data["layers"][layer]["contexts"].get(key)
        return bucket["axes"].get(axis) if bucket else None

    @staticmethod
    def _global_choice(entry_list: Iterable[Mapping[str, Any]]) -> Optional[dict[str, Any]]:
        usable = [entry for entry in entry_list if entry.get("status") in ("provisional", "stable_in_context")]
        if not usable:
            return None
        winners = {entry["preference"] for entry in usable}
        if len(winners) != 1:
            return None
        winner = next(iter(winners))
        winner_weight = sum(entry["values"][winner]["weight"] for entry in usable)
        total_weight = sum(sum(item["weight"] for item in entry["values"].values()) for entry in usable)
        return {
            "value": winner,
            "confidence": round(winner_weight / total_weight, 6) if total_weight else 0.0,
            "status": "cross-context-consensus" if len(usable) > 1 else usable[0]["status"],
        }

    def resolve(
        self,
        *,
        layer: str,
        context: Optional[Mapping[str, str]] = None,
        hard_truth: Optional[Mapping[str, str]] = None,
        current_task: Optional[Mapping[str, str]] = None,
        defaults: Optional[Mapping[str, str]] = None,
        language: str,
    ) -> dict[str, Any]:
        layer = _layer(layer)
        language = _language(language)
        context = _context(context)
        hard_truth = _feature_map(hard_truth, "hard_truth", language)
        current_task = _feature_map(current_task, "current_task", language)
        defaults = _feature_map(defaults, "defaults", language)
        snapshot = self.status()["snapshot"]
        context_key = _context_key(context)
        axes = set(hard_truth) | set(current_task) | set(defaults)
        language_data = snapshot["languages"].get(
            language,
            {"axis_schema_version": AXIS_SCHEMA_VERSION, "layers": {item: {"contexts": {}} for item in LAYERS}},
        )
        layer_contexts = language_data["layers"][layer]["contexts"]
        for bucket in layer_contexts.values():
            axes.update(bucket["axes"])
        resolved: dict[str, Any] = {}
        needs_recheck = []

        for axis in sorted(axes):
            contextual = self._axis_entry(language_data, layer, context_key, axis)
            global_entry = self._axis_entry(language_data, layer, "global", axis)
            contextual_declaration_conflict = bool(
                contextual
                and contextual.get("declaration")
                and contextual["declaration"]["status"] == "needs_recheck"
            )
            contextual_choice_conflict = bool(
                contextual and contextual.get("needs_recheck")
            )
            global_declaration_conflict = bool(
                context_key != "global"
                and global_entry
                and global_entry.get("declaration")
                and global_entry["declaration"]["status"] == "needs_recheck"
            )
            global_choice_conflict = bool(
                context_key != "global"
                and global_entry
                and global_entry.get("needs_recheck")
            )
            if contextual_declaration_conflict:
                needs_recheck.append({"axis": axis, "scope": "context", "reason": "conflicting_declarations"})
            if contextual_choice_conflict:
                needs_recheck.append({"axis": axis, "scope": "context", "reason": "conflicting_choices"})
            if global_declaration_conflict:
                needs_recheck.append({"axis": axis, "scope": "global", "reason": "conflicting_declarations"})
            if global_choice_conflict:
                needs_recheck.append({"axis": axis, "scope": "global", "reason": "conflicting_choices"})
            if axis in hard_truth:
                resolved[axis] = {
                    "value": hard_truth[axis],
                    "source": "hard_truth",
                    "precedence": 1,
                    "confidence": 1.0,
                    "status": "explicit",
                }
                continue
            if axis in current_task:
                resolved[axis] = {
                    "value": current_task[axis],
                    "source": "current_task",
                    "precedence": 2,
                    "confidence": 1.0,
                    "status": "explicit",
                }
                continue
            if contextual_declaration_conflict:
                if axis in defaults:
                    resolved[axis] = {
                        "value": defaults[axis],
                        "source": "generic_default",
                        "precedence": 6,
                        "confidence": 0.0,
                        "status": "generic",
                    }
                continue
            if contextual and contextual.get("declaration") and contextual["declaration"]["status"] == "confirmed":
                declaration = contextual["declaration"]
                resolved[axis] = {
                    "value": declaration["value"],
                    "source": "context_explicit",
                    "precedence": 3,
                    "confidence": declaration["confidence"],
                    "status": "explicit",
                }
                continue
            if contextual_choice_conflict:
                if axis in defaults:
                    resolved[axis] = {
                        "value": defaults[axis],
                        "source": "generic_default",
                        "precedence": 6,
                        "confidence": 0.0,
                        "status": "generic",
                    }
                continue
            if contextual and contextual.get("status") in ("provisional", "stable_in_context"):
                resolved[axis] = {
                    "value": contextual["preference"],
                    "source": "context_repeated_choices",
                    "precedence": 4,
                    "confidence": contextual["confidence"],
                    "status": contextual["status"],
                }
                continue
            if (
                global_entry
                and global_entry.get("declaration")
                and global_entry["declaration"]["status"] == "confirmed"
            ):
                declaration = global_entry["declaration"]
                resolved[axis] = {
                    "value": declaration["value"],
                    "source": "global_explicit",
                    "precedence": 5,
                    "confidence": declaration["confidence"],
                    "status": "explicit",
                }
                continue
            if global_declaration_conflict or global_choice_conflict:
                if axis in defaults:
                    resolved[axis] = {
                        "value": defaults[axis],
                        "source": "generic_default",
                        "precedence": 6,
                        "confidence": 0.0,
                        "status": "generic",
                    }
                continue
            candidates = []
            for bucket in layer_contexts.values():
                entry = bucket["axes"].get(axis)
                if entry:
                    candidates.append(entry)
            global_choice = self._global_choice(candidates)
            if global_choice:
                resolved[axis] = {
                    "value": global_choice["value"],
                    "source": "global_choice_pattern",
                    "precedence": 5,
                    "confidence": global_choice["confidence"],
                    "status": global_choice["status"],
                }
                continue
            if axis in defaults:
                resolved[axis] = {
                    "value": defaults[axis],
                    "source": "generic_default",
                    "precedence": 6,
                    "confidence": 0.0,
                    "status": "generic",
                }

        return {
            "profile_id": self.profile_id,
            "persistence": self.persistence,
            "language": language,
            "axis_schema_version": AXIS_SCHEMA_VERSION,
            "layer": layer,
            "context": context,
            "precedence": [
                "hard_truth",
                "current_task",
                "context_explicit",
                "context_repeated_choices",
                "global_profile",
                "generic_default",
            ],
            "needs_recheck": needs_recheck,
            "resolved": resolved,
        }

    def export_package(self) -> dict[str, Any]:
        status = self.status()
        return {
            "export_schema_version": SCHEMA_VERSION,
            "storage_mode": "features_only",
            "source_profile_id": self.profile_id,
            "exported_at": _now(),
            "events": self._events(),
            "snapshot": status["snapshot"],
        }

    def import_package(self, package: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {"export_schema_version", "storage_mode", "source_profile_id", "exported_at", "events", "snapshot"}
        if not isinstance(package, Mapping) or set(package) != allowed:
            raise ProfileError("invalid export package fields")
        if package["export_schema_version"] != SCHEMA_VERSION or package["storage_mode"] != "features_only":
            raise ProfileError("unsupported export package")
        _canonical_uuid(package["source_profile_id"], "source_profile_id")
        _parse_timestamp(package["exported_at"])
        if not isinstance(package["events"], list):
            raise ProfileError("export package events must be an array")
        if len(package["events"]) > MAX_IMPORT_EVENTS:
            raise ProfileError(f"import package exceeds {MAX_IMPORT_EVENTS} events")
        imported_events = [_validate_event(event) for event in package["events"]]
        _reduce_events(package["source_profile_id"], imported_events, "persistent")
        self.initialize()
        imported_count = 0
        with self._locked():
            events = self._events()
            existing = {event["event_id"]: event for event in events}
            for event in imported_events:
                prior = existing.get(event["event_id"])
                if prior and _semantic_event(prior) != _semantic_event(event):
                    raise ProfileError("import event_id conflicts with existing event")
            for event in imported_events:
                prior = existing.get(event["event_id"])
                if prior:
                    continue
                if self.session_only:
                    self._memory()["events"].append(event)
                else:
                    fd = os.open(self.events_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | NOFOLLOW, FILE_MODE)
                    try:
                        os.write(fd, (json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                events.append(event)
                existing[event["event_id"]] = event
                imported_count += 1
            snapshot = self._write_snapshot(events)
        return {
            "profile_id": self.profile_id,
            "persistence": self.persistence,
            "imported_event_count": imported_count,
            "snapshot": snapshot,
        }

    def migrate(self) -> dict[str, Any]:
        if self.session_only:
            return self.rebuild()
        with self._locked():
            if not self.manifest_path.exists():
                raise ProfileError("profile is not initialized")
            self._assert_safe_layout()
            manifest = _read_json_nofollow(self.manifest_path)
            version = manifest.get("schema_version")
            if not isinstance(version, int) or version > SCHEMA_VERSION or version < 1:
                raise ProfileError("no safe migration is available for this schema version")
            os.chmod(self.profile_dir, DIR_MODE)
            for path in (self.manifest_path, self.events_path, self.lock_path):
                if path.exists():
                    os.chmod(path, FILE_MODE)
            events = self._events()
            snapshot = self._write_snapshot(events)
        return {
            "profile_id": self.profile_id,
            "from_version": version,
            "to_version": SCHEMA_VERSION,
            "changed": False,
            "migration": "no_op_current_schema",
            "backup": None,
            "snapshot": snapshot,
        }

    def doctor(self) -> dict[str, Any]:
        errors: list[str] = []
        try:
            manifest = self._manifest()
            events = self._events()
            expected = _reduce_events(self.profile_id, events, self.persistence)
            if self.session_only:
                actual = self._memory().get("snapshot")
            elif self.snapshot_path.exists():
                self._assert_safe_layout()
                actual = _read_json_nofollow(self.snapshot_path)
            else:
                actual = None
            if actual != expected:
                errors.append("current snapshot does not match the event log; run rebuild")
            if manifest["schema_version"] != SCHEMA_VERSION:
                errors.append("manifest schema version mismatch")
            if not self.session_only:
                protected_paths = (
                    (self.root, DIR_MODE),
                    (self.profile_dir, DIR_MODE),
                    (self.snapshot_path.parent, DIR_MODE),
                    (self.manifest_path, FILE_MODE),
                    (self.events_path, FILE_MODE),
                    (self.snapshot_path, FILE_MODE),
                    (self.lock_path, FILE_MODE),
                )
                for path, mode in protected_paths:
                    if not path.exists():
                        errors.append(f"missing path: {path.name}")
                    elif stat.S_IMODE(path.stat().st_mode) != mode:
                        errors.append(f"unsafe permissions on: {path.name}")
        except (OSError, json.JSONDecodeError, ProfileError) as exc:
            errors.append(str(exc))
        return {"profile_id": self.profile_id, "persistence": self.persistence, "healthy": not errors, "errors": errors}

    def delete(self, *, confirm: bool = False) -> dict[str, Any]:
        if not confirm:
            raise ProfileError("delete requires explicit confirmation")
        if self.session_only:
            existed = self._sessions.pop(self.profile_id, None) is not None
        else:
            self._assert_safe_layout()
            resolved_root = self.root.resolve()
            resolved_profile = self.profile_dir.resolve()
            if resolved_profile.parent != resolved_root:
                raise ProfileError("refusing to delete a path outside the profiles root")
            existed = self.profile_dir.exists()
            if existed:
                shutil.rmtree(self.profile_dir)
        return {"profile_id": self.profile_id, "persistence": self.persistence, "deleted": existed}


def _pairs(values: Optional[list[str]], label: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in values or []:
        if "=" not in item:
            raise ProfileError(f"{label} must use key=value")
        key, value = item.split("=", 1)
        key = _token(key, f"{label} key")
        value = _token(value, f"{label} value")
        if key in result:
            raise ProfileError(f"duplicate {label} key: {key}")
        result[key] = value
    return result


def _add_profile_id(parser: argparse.ArgumentParser, required: bool = True) -> None:
    parser.add_argument("--profile-id", required=required)


def _add_context(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--context", action="append", help="Feature pair key=value; repeatable")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Features-only literary Chinese preference profile")
    parser.add_argument("--root", type=Path, help="Override the profiles root")
    parser.add_argument(
        "--session-only",
        action="store_true",
        help="Use command-local state; only embedded callers can reuse it",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init")
    _add_profile_id(init, required=False)
    for name in ("status", "rebuild", "migrate", "doctor"):
        command = commands.add_parser(name)
        _add_profile_id(command)

    choice = commands.add_parser("record-choice")
    _add_profile_id(choice)
    choice.add_argument("--language", choices=tuple(AXIS_REGISTRY), required=True)
    choice.add_argument("--layer", choices=LAYERS, required=True)
    choice.add_argument("--axis", required=True)
    choice.add_argument("--a-value", required=True)
    choice.add_argument("--b-value", required=True)
    choice.add_argument("--choice", choices=("a", "b", "skip", "no_preference"), required=True)
    choice.add_argument("--task-id", required=True)
    choice.add_argument("--event-id")
    choice.add_argument("--source", choices=("explicit_choice", "manual_confirmed_edit"), default="explicit_choice")
    choice.add_argument("--weight", type=float)
    _add_context(choice)

    declaration = commands.add_parser("record-declaration")
    _add_profile_id(declaration)
    declaration.add_argument("--language", choices=tuple(AXIS_REGISTRY), required=True)
    declaration.add_argument("--layer", choices=LAYERS, required=True)
    declaration.add_argument("--axis", required=True)
    declaration.add_argument("--value", required=True)
    declaration.add_argument("--task-id", required=True)
    declaration.add_argument("--event-id")
    declaration.add_argument(
        "--source",
        choices=("explicit_declaration", "manual_confirmed_edit", "advanced_annotated"),
        default="explicit_declaration",
    )
    declaration.add_argument("--weight", type=float)
    _add_context(declaration)

    undo = commands.add_parser("undo")
    _add_profile_id(undo)
    undo.add_argument("--target-event-id", required=True)
    undo.add_argument("--event-id")

    resolve = commands.add_parser("resolve")
    _add_profile_id(resolve)
    resolve.add_argument("--language", choices=tuple(AXIS_REGISTRY), required=True)
    resolve.add_argument("--layer", choices=LAYERS, required=True)
    _add_context(resolve)
    resolve.add_argument("--hard", action="append", help="Hard truth feature axis=value")
    resolve.add_argument("--task", action="append", help="Current task feature axis=value")
    resolve.add_argument("--default", action="append", help="Generic default feature axis=value")

    export = commands.add_parser("export")
    _add_profile_id(export)
    export.add_argument("--output", type=Path, help="Write package atomically instead of stdout")

    import_command = commands.add_parser("import")
    _add_profile_id(import_command, required=False)
    import_command.add_argument("--input", type=Path, required=True)

    delete = commands.add_parser("delete")
    _add_profile_id(delete)
    delete.add_argument("--yes", action="store_true")
    return parser


def _json_out(value: Mapping[str, Any], handle=sys.stdout) -> None:
    json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2)
    handle.write("\n")


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        profile_id = getattr(args, "profile_id", None) or str(uuid.uuid4())
        store = TasteProfileStore(profile_id, root=args.root, session_only=args.session_only)
        command = args.command
        if command == "init":
            result = store.initialize()
        elif command == "status":
            result = store.status()
        elif command == "record-choice":
            result = store.record_choice(
                language=args.language,
                layer=args.layer,
                axis=args.axis,
                a_value=args.a_value,
                b_value=args.b_value,
                choice=args.choice,
                context=_pairs(args.context, "context"),
                task_id=args.task_id,
                event_id=args.event_id,
                source=args.source,
                weight=args.weight,
            )
        elif command == "record-declaration":
            result = store.record_declaration(
                language=args.language,
                layer=args.layer,
                axis=args.axis,
                value=args.value,
                context=_pairs(args.context, "context"),
                task_id=args.task_id,
                event_id=args.event_id,
                source=args.source,
                weight=args.weight,
            )
        elif command == "undo":
            result = store.undo(args.target_event_id, event_id=args.event_id)
        elif command == "rebuild":
            result = store.rebuild()
        elif command == "resolve":
            result = store.resolve(
                language=args.language,
                layer=args.layer,
                context=_pairs(args.context, "context"),
                hard_truth=_pairs(args.hard, "hard"),
                current_task=_pairs(args.task, "task"),
                defaults=_pairs(args.default, "default"),
            )
        elif command == "export":
            result = store.export_package()
            if args.output:
                store._atomic_json(args.output.expanduser(), result, secure_parent=False)
                result = {"profile_id": store.profile_id, "exported": True, "output": str(args.output.expanduser())}
        elif command == "import":
            if args.input.stat().st_size > 10 * 1024 * 1024:
                raise ProfileError("import package exceeds 10 MiB")
            with args.input.open(encoding="utf-8") as handle:
                package = json.load(handle)
            result = store.import_package(package)
        elif command == "migrate":
            result = store.migrate()
        elif command == "doctor":
            result = store.doctor()
        elif command == "delete":
            result = store.delete(confirm=args.yes)
        else:  # pragma: no cover - argparse makes this unreachable
            raise ProfileError("unsupported command")
        if args.session_only and isinstance(result, dict):
            result.setdefault("notice", SESSION_NOTICE)
        _json_out(result)
        return 0
    except (OSError, json.JSONDecodeError, ProfileError) as exc:
        _json_out({"error": str(exc), "ok": False}, sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
