"""Which iOS Simulator background services to switch off, and the files that say so.

A simulator runs a launchd of its own with several hundred services. launchd
keeps a list of overrides, label to true or false, and does not load a service
whose override is true. `simulator slim` sets such overrides for services that
the app under test does not use. This module decides which ones, and reads and
writes the files. It runs no tool, asks no device and prints nothing: the
actions themselves are in `simulator_slim.py`, the services in
`ios_slim_catalog.py`.

It works with three files:

- the override store, a property list on the Mac that launchd reads when the
  simulator boots. The format is launchd's, and other software writes to it too;
- the state file, Autonom's own record per simulator: what each entry held
  before Autonom changed it, so that `restore` can put exactly that back;
- the profile file, which describes what should be off and belongs to the
  user's project (`schemas/slim-profile-v1.schema.json`).

Two rules hold in every function. A label is only ever changed when the catalog
lists it or Autonom's own state file records it; every other entry of the store
keeps its value and type. And a state file that names labels, categories or
features of an earlier catalog stays usable: `restore` puts back every label it
records, and so does `apply` with those the present catalog does not list.
"""
from __future__ import annotations

import json
import os
import plistlib
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, NamedTuple

from . import errors, ios_prefs
from . import ios_slim_catalog as catalog
from .contracts import utc_now

# Services that other commands of Autonom depend on.
SERVICE_PHOTOS = "com.apple.assetsd"
SERVICE_UNIVERSAL_LINKS = "com.apple.swcd"
SERVICE_PUSH = "com.apple.apsd"

WARN_UNIVERSAL_LINKS_OFF = "slim_universal_links_off"
WARN_PUSH_OFF = "slim_push_off"

# They may be switched off, but no preset does it and `disable` asks first.
CORE_KEEP = {
    SERVICE_PHOTOS: "photo library and media import",
    SERVICE_UNIVERSAL_LINKS: "universal links",
    SERVICE_PUSH: "push notifications",
}

DEFAULT_PRESET = "optimized"
PRESETS = {
    "stock": "Switches nothing off: the simulator as Xcode makes it.",
    "optimized": "Switches off the areas that an ordinary app under test hardly notices.",
    "minimal": "Switches off every service in the catalog except photo import, universal "
               "links and push. Name what the app needs with need, enable or keep.",
}

PROFILE_SCHEMA = "autonom.slim-profile/v1"
STATE_SCHEMA = "autonom.slim-state/v1"
STATUS_APPLIED = "applied"
STATUS_NOT_PERSISTED = "not_persisted"

_LIST_FIELDS = ("need", "enable", "disable", "keep")
_TEXT_FIELDS = ("name", "description")
PROFILE_FIELDS = ("schema", "preset", *_LIST_FIELDS, *_TEXT_FIELDS)
SETTINGS = ("preset", *_LIST_FIELDS)

_LIST_IDS = "'autonom simulator slim presets' lists the valid presets, features and categories."
_KEEP_HINT = ("keep takes single services of ios_slim_catalog.py. To keep a whole area use enable, "
              "for what an app needs use need; 'autonom simulator slim presets' lists those ids.")

# --- the catalog, indexed ----------------------------------------------------------

PROTECTED_LABELS = frozenset(catalog.PROTECTED)
CATEGORY_BY_ID = {item["id"]: item for item in catalog.CATEGORIES}
FEATURE_BY_ID = {item["id"]: item for item in catalog.FEATURES}
CATALOG_LABELS = frozenset(
    label for item in catalog.CATEGORIES for label in item["labels"]) - PROTECTED_LABELS


def category_labels(category_id: str) -> frozenset[str]:
    """The labels of a category that may be switched off."""
    return CATALOG_LABELS.intersection(CATEGORY_BY_ID[category_id]["labels"])


def feature_labels(feature_id: str) -> frozenset[str]:
    """The labels a feature relies on, without the protected ones: those are
    always on."""
    return CATALOG_LABELS.intersection(FEATURE_BY_ID[feature_id]["labels"])


def catalog_reply() -> dict[str, Any]:
    """What `simulator slim presets` shows of the catalog."""
    presets = []
    for preset, description in PRESETS.items():
        labels = resolve({"preset": preset})
        presets.append({"id": preset, "description": description,
                        "disabled_labels": len(labels),
                        "disabled_categories": [name for name in CATEGORY_BY_ID
                                                if labels & category_labels(name)]})
    return {
        "presets": presets,
        "default_preset": DEFAULT_PRESET,
        "core_keep": dict(CORE_KEEP),
        # labels are counted, not listed: the reply stays small enough to read
        "categories": [{**item, "labels": len(category_labels(item["id"]))}
                       for item in catalog.CATEGORIES],
        "features": [{"id": item["id"], "name": item["name"], "labels": len(item["labels"]),
                      "protected": len(PROTECTED_LABELS.intersection(item["labels"]))}
                     for item in catalog.FEATURES],
        "protected": dict(catalog.PROTECTED),
        "total_labels": len(CATALOG_LABELS),
        "measured_on": catalog.MEASURED_ON,
        "profile_schema": PROFILE_SCHEMA,
    }


def _optimized_categories() -> list[str]:
    return [item["id"] for item in catalog.CATEGORIES if item["optimized"]]


# --- profiles ----------------------------------------------------------------------


def _shown(value: Any) -> str:
    """A value as it appears in an error: text as it is, anything else as JSON."""
    return value if isinstance(value, str) else json.dumps(value, default=repr)


def profile_error(field: str, value: Any, problem: str, hint: str = _LIST_IDS,
                  ) -> errors.AutonomError:
    """`slim_profile_invalid` for one field. ``problem`` is a sentence with `{}`
    where the offending value goes."""
    item = _shown(value)
    quoted = f"'{item}'" if isinstance(value, str) else item
    # not str.format: the rest of the sentence may quote text with braces
    return errors.AutonomError(errors.SLIM_PROFILE_INVALID, problem.replace("{}", quoted, 1),
                               hint, field=field, item=item)


def _names(field: str, value: Any) -> list[str]:
    """A list setting as a list of names: trimmed, without blanks and repeats."""
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split(",")
    elif not isinstance(value, (list, tuple)):
        raise profile_error(field, value, f"{field} must be a list of names, got {{}}",
                            f"Give {field} as a JSON list or as one comma-separated text.")
    names: dict[str, None] = {}
    for item in value:
        if not isinstance(item, str):
            raise profile_error(field, item, f"{field} holds {{}}, which is not a name",
                                f"Every item of {field} must be text.")
        if item.strip():
            names[item.strip()] = None
    return list(names)


_KNOWN_NAMES: dict[str, tuple[Mapping[str, Any] | frozenset[str], str]] = {
    "need": (FEATURE_BY_ID, "a feature"),
    "enable": (CATEGORY_BY_ID, "a category"),
    "disable": (CATEGORY_BY_ID, "a category"),
    "keep": (CATALOG_LABELS, "a service label that can be switched off"),
}


def validate_profile(raw: Any, *, require_schema: bool = False) -> dict[str, Any]:
    """The normalized profile for user input: every setting present, every name
    known. Raises `slim_profile_invalid` naming the ``field`` and the ``item``."""
    if not isinstance(raw, Mapping):
        raise errors.AutonomError(
            errors.SLIM_PROFILE_INVALID, "a slim profile must be a JSON object",
            f'Start with {{"schema": "{PROFILE_SCHEMA}", "preset": "{DEFAULT_PRESET}"}}.',
            field="profile", item="profile")
    unknown = sorted((key for key in raw if key not in PROFILE_FIELDS), key=str)
    if unknown:
        raise profile_error(_shown(unknown[0]), unknown[0], "a slim profile has no field {}",
                            "Fields: " + ", ".join(PROFILE_FIELDS) + ".")
    if "schema" in raw:
        if raw["schema"] != PROFILE_SCHEMA:
            raise profile_error("schema", raw["schema"], "unknown profile schema {}",
                                f'This version reads "{PROFILE_SCHEMA}".')
    elif require_schema:
        raise profile_error("schema", "schema", "the profile has no field {}",
                            f'Add "schema": "{PROFILE_SCHEMA}".')
    preset = raw.get("preset", DEFAULT_PRESET)
    if not isinstance(preset, str) or preset not in PRESETS:
        raise profile_error("preset", preset, "unknown preset {}",
                            "Presets: " + ", ".join(PRESETS) + ".")
    profile: dict[str, Any] = {"schema": PROFILE_SCHEMA, "preset": preset}
    for field in _LIST_FIELDS:
        known, kind = _KNOWN_NAMES[field]
        profile[field] = _names(field, raw.get(field))
        for name in profile[field]:
            if name not in known:
                raise profile_error(field, name, f"{field}: {{}} is not {kind}",
                                    _KEEP_HINT if field == "keep" else _LIST_IDS)
    for field in _TEXT_FIELDS:
        if field in raw:
            if not isinstance(raw[field], str):
                raise profile_error(field, raw[field], f"{field} must be text, got {{}}",
                                    f"Give {field} as one JSON string, or leave it out.")
            profile[field] = raw[field]
    return profile


def load_profile(path: str | Path) -> dict[str, Any]:
    """The profile in a JSON file. A file that cannot be read or is no valid
    profile raises `slim_profile_invalid`."""
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8")
    except (OSError, ValueError, RuntimeError) as exc:
        raise profile_error("profile", str(path), f"cannot read the profile {{}}: {exc}",
                            "Pass the path of a slim profile; 'autonom simulator slim suggest' "
                            "can write one for an app.") from exc
    try:
        raw = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise profile_error("profile", str(path), f"the profile {{}} is not valid JSON: {exc}",
                            "Correct the file; its format is described in "
                            "schemas/slim-profile-v1.schema.json.") from exc
    return validate_profile(raw, require_schema=True)


def has_settings(values: Mapping[str, Any]) -> bool:
    """Whether control values say what should be off, by settings or by file."""
    return "profile" in values or any(key in values for key in SETTINGS)


def profile_from_values(values: Mapping[str, Any]) -> dict[str, Any]:
    """The profile that control values describe; the default preset when they
    describe none. ``profile`` names a file and stands alone."""
    given = {key: values[key] for key in SETTINGS if key in values}
    if "profile" not in values:
        return validate_profile(given)
    if given:
        first = min(given)
        raise profile_error(first, first, "profile=<path> cannot be combined with {}",
                            "Put every setting into the profile file, or leave profile out.")
    path = values["profile"]
    if not isinstance(path, str) or not path.strip():
        raise profile_error("profile", path, "profile must be the path of a file, got {}",
                            "Pass --value profile=<path of a slim profile>.")
    return load_profile(path)


def _named(profile: Mapping[str, Any], field: str) -> list[str]:
    """A list setting of a profile that may come from a state file, where nobody
    checked it."""
    value = profile.get(field)
    return [name for name in value if isinstance(name, str)] if isinstance(
        value, (list, tuple)) else []


def resolve(profile: Mapping[str, Any]) -> frozenset[str]:
    """The labels a profile switches off. What the user wants kept wins over
    what is switched off, and only `stock` with an explicit ``disable`` reaches
    the core services.

    Names the catalog does not know count for nothing. User input was validated
    before; a profile stored by an earlier version may still hold some.
    """
    preset = profile.get("preset", DEFAULT_PRESET)
    off: set[str] = set()
    if preset == "minimal":
        off.update(CATALOG_LABELS)
    switched_off = [*(_optimized_categories() if preset == "optimized" else ()),
                    *_named(profile, "disable")]
    for name in switched_off:
        if name in CATEGORY_BY_ID:
            off |= category_labels(name)
    for name in _named(profile, "enable"):
        if name in CATEGORY_BY_ID:
            off -= category_labels(name)
    for name in _named(profile, "need"):
        if name in FEATURE_BY_ID:
            off -= feature_labels(name)
    off.difference_update(_named(profile, "keep"))
    if preset != "stock":
        off.difference_update(CORE_KEEP)
    return frozenset(off)


class NamedServices(NamedTuple):
    """What the ``ids`` of a live action stand for."""

    labels: frozenset[str]  # may be switched
    named: list[str]        # those the caller wrote as labels
    protected: list[str]    # covered by a feature, but not switched by a live action


def resolve_ids(ids: Iterable[str]) -> NamedServices:
    """Read each id as a category, else a feature, else a label. Anything else
    raises `slim_profile_invalid` with ``item``."""
    labels: set[str] = set()
    named: list[str] = []
    protected: set[str] = set()
    for item in ids:
        if item in CATEGORY_BY_ID:
            labels |= category_labels(item)
        elif item in FEATURE_BY_ID:
            labels |= feature_labels(item)
            protected.update(PROTECTED_LABELS.intersection(FEATURE_BY_ID[item]["labels"]))
        elif item in CATALOG_LABELS:
            labels.add(item)
            if item not in named:
                named.append(item)
        elif item in PROTECTED_LABELS:
            raise profile_error(
                "ids", item, "enable and disable do not switch {}, because it has to stay on: "
                + catalog.PROTECTED[item],
                "If it is off all the same, 'autonom simulator slim restore --value all=true' "
                "switches it on.")
        else:
            raise profile_error("ids", item, "{} is no category, feature or service label "
                                "of the catalog")
    return NamedServices(frozenset(labels), named, sorted(protected))


# --- runtime and identity ----------------------------------------------------------

# The oldest version Autonom accepts for each platform. This is a limit we set, not
# one we measured: we saw the store at work on iOS 27.3 and watchOS 27.3 only. What a
# runtime really does is seen after the boot, when `apply` reads the overrides back.
_PERSISTENT_SINCE = {"iOS": (18, 5), "tvOS": (18, 5), "watchOS": (11, 5),
                     "xrOS": (2, 5), "visionOS": (2, 5)}
_RUNTIME = re.compile(r"(?:.*\.)?([A-Za-z]+)-(\d+)(?:-(\d+))?(?:-\d+)*")
_UDID = re.compile(r"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}")


def persistent_supported(runtime_identifier: str | None) -> bool:
    """Compare a CoreSimulator runtime identifier with `_PERSISTENT_SINCE`. False
    for an older version, a platform that is not listed, None, and text that is no
    such identifier."""
    match = _RUNTIME.fullmatch(runtime_identifier or "")
    if not match or match.group(1) not in _PERSISTENT_SINCE:
        return False
    return (int(match.group(2)), int(match.group(3) or 0)) >= _PERSISTENT_SINCE[match.group(1)]


def require_udid(udid: Any) -> str:
    """The UDID, if it is exactly one. It becomes part of a path, and simctl
    reads `all` and `booted` as more than one simulator."""
    if isinstance(udid, str) and _UDID.fullmatch(udid):
        return udid
    raise errors.AutonomError(
        errors.INVALID_VALUE, f"{udid!r} is not the UDID of one simulator",
        "Pass --udid with the full UDID; 'autonom devices' lists them.", target_id=udid)


# --- files -------------------------------------------------------------------------


def replace_file(path: Path, data: bytes, mode: int) -> None:
    """Put a file with this content and these permission bits at ``path``, by
    renaming a temporary one from the same folder, which has to exist. An `OSError`
    is passed on, and the temporary file is removed first."""
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                             dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as file:
            os.fchmod(file.fileno(), mode)
            file.write(data)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


# --- the override store ------------------------------------------------------------

STORE_ROOT_ENV = "AUTONOM_SIMDEVICE_TMP_ROOT"
_STORE_ROOT = "/private/var/tmp"
# launchd empties the file before it writes it anew. In the first seconds after a
# boot that took up to 0.4 s, and it began after launchctl had returned.
_REWRITE_PAUSES = (0.1, 0.2, 0.4, 0.8)


def store_path(udid: str) -> Path:
    """Where the launchd of this simulator keeps its overrides. Not in the device
    folder: `simctl erase` leaves this file alone."""
    root = Path(os.environ.get(STORE_ROOT_ENV) or _STORE_ROOT)
    return root / f"com.apple.CoreSimulator.SimDevice.{require_udid(udid)}" / "disabled.plist"


def _store_error(path: Path, problem: str, hint: str) -> errors.AutonomError:
    return errors.AutonomError(errors.BACKEND_FAILED, f"{path}: {problem}", hint,
                               store=str(path))


def read_store(udid: str) -> dict[str, Any]:
    """Every entry of the store, foreign ones included; no entries when there is no
    file. A file that is damaged or cannot be read raises `backend_failed`."""
    path = store_path(udid)
    hint = ("launchd starts everything when it cannot read this file. Shut the simulator "
            "down, move the file away and retry.")
    try:
        data = path.read_bytes()
        for pause in _REWRITE_PAUSES:
            if data:
                break
            time.sleep(pause)
            data = path.read_bytes()
        entries = plistlib.loads(data)
    except FileNotFoundError:
        return {}
    except Exception as exc:  # noqa: BLE001 - plistlib lets many kinds through on damage
        raise _store_error(path, f"the list of disabled services cannot be read ({exc})",
                           hint) from exc
    if not isinstance(entries, dict):
        raise _store_error(path, "the list of disabled services is not a dictionary", hint)
    return entries


def disabled_in(entries: Mapping[str, Any]) -> frozenset[str]:
    """The labels a store disables. launchd takes only the boolean true for it:
    the number 1 or a text leaves the service on."""
    return frozenset(label for label, value in entries.items() if value is True)


def merged_entries(entries: Mapping[str, Any], *, disable: Iterable[str] = (),
                   enable: Iterable[str] = (),
                   restore: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """A copy of ``entries`` with catalog labels changed: true for ``disable``,
    false for ``enable``, and for ``restore`` the given value, where None removes
    the entry. A label outside the catalog raises `invalid_value`."""
    changes = {**dict.fromkeys(disable, True), **dict.fromkeys(enable, False),
               **(restore or {})}
    foreign = sorted(changes.keys() - CATALOG_LABELS)
    if foreign:
        raise errors.AutonomError(
            errors.INVALID_VALUE, f"{foreign[0]} is not a service Autonom switches",
            "Only services of the catalog can be switched; 'autonom simulator slim presets' "
            "shows its categories.", label=foreign[0])
    return _changed(entries, changes)


def _changed(entries: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """`merged_entries` without the check, for labels a state file records."""
    merged = {**entries, **changes}
    return {label: value for label, value in merged.items()
            if value is not None or label not in changes}


def write_store(udid: str, entries: Mapping[str, Any]) -> Path:
    """Replace the store. Any failure raises `backend_failed` and leaves the old
    file as it was."""
    path = store_path(udid)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        replace_file(path, plistlib.dumps(dict(entries), sort_keys=True), 0o644)
    except Exception as exc:  # noqa: BLE001 - plistlib refuses values with several kinds
        raise _store_error(path, f"the list of disabled services cannot be written ({exc})",
                           "Check the free space and the permissions of that folder, then "
                           "retry.") from exc
    return path


# --- comparing and summing up ------------------------------------------------------

_OVERRIDE_LINE = re.compile(r'"([^"]+)"\s*=>\s*(\w+)')
# iOS 27.3 prints `disabled` and `enabled`. `true` is accepted as well, in case another
# runtime prints the value of the store; none of those we ran does.
_OFF_WORDS = frozenset({"disabled", "true"})


def parse_print_disabled(text: str | None) -> frozenset[str]:
    """The labels that are off in the output of `launchctl print-disabled`, which
    has one line `"label" => disabled` or `"label" => enabled` per override. Lines
    of another form are passed over."""
    found = (_OVERRIDE_LINE.search(line) for line in (text or "").splitlines())
    return frozenset(match.group(1) for match in found
                     if match and match.group(2).lower() in _OFF_WORDS)


def delta(off_now: Iterable[str], off_then: Iterable[str],
          scope: Iterable[str] = CATALOG_LABELS) -> tuple[list[str], list[str]]:
    """(to switch off, to switch on) so that ``off_then`` is off in place of
    ``off_now``, both sorted. Labels outside ``scope`` are left out."""
    within = frozenset(scope)
    now, then = within.intersection(off_now), within.intersection(off_then)
    return sorted(then - now), sorted(now - then)


def compare(off_now: Iterable[str], expected: Iterable[str],
            scope: Iterable[str] = CATALOG_LABELS) -> dict[str, Any]:
    """`delta` as a verdict. ``missing``: should be off and is on. ``extra``: is
    off and should be on."""
    missing, extra = delta(off_now, expected, scope)
    return {"ok": not missing and not extra, "missing": missing, "extra": extra}


def summarize(disabled: Iterable[str], expected: Iterable[str] | None = None) -> dict[str, Any]:
    """The disabled set in terms of the catalog. ``expected`` is what the state
    file says should be off, so that a custom profile reads as `slim` and not as
    a stray change; it may name labels of an earlier catalog."""
    everything = frozenset(disabled)
    known = everything & CATALOG_LABELS
    categories: dict[str, list[str]] = {"on": [], "off": [], "partial": []}
    for category_id in CATEGORY_BY_ID:
        labels = category_labels(category_id)
        off = labels & known
        categories["on" if not off else "off" if off == labels else "partial"].append(
            category_id)
    preset = next((name for name in PRESETS if resolve({"preset": name}) == known), None)
    wanted = frozenset(expected or ())
    seen = everything & (CATALOG_LABELS | wanted)
    if not seen:
        state = "stock"
    elif preset not in (None, "stock") or seen == wanted:
        state = "slim"
    else:
        state = "partial"
    return {"state": state, "disabled": len(known), "total": len(CATALOG_LABELS),
            "categories": categories, "matches_preset": preset}


def split_pairs(off: Iterable[str]) -> list[dict[str, str]]:
    """The pairs of the catalog of which only the service that is needed is off."""
    off = frozenset(off)
    return [pair for pair in catalog.PAIRS if pair["needs"] in off and pair["label"] not in off]


# --- the state file ----------------------------------------------------------------
#
# `previous` maps every label Autonom has changed to the entry it found there,
# null for none; `written` maps it to what Autonom left. While the store still
# holds the written value, the change is Autonom's to undo. Once it holds
# something else, somebody changed it since, and the record no longer applies.
# `pending` is written before a running launchd is asked to switch services: the
# entries they will get. Until a later record settles it, either value counts.

_NO_ENTRY = object()


@dataclass(frozen=True)
class SavedState:
    """The state file of one simulator. ``problem`` says why a file that exists
    cannot be used; ``state`` is None then, as it is for a missing file."""

    path: Path
    exists: bool
    state: dict[str, Any] | None = None
    problem: str | None = None


def state_path(udid: str) -> Path:
    return ios_prefs.state_root() / "simulator-slim" / f"{require_udid(udid)}.json"


def saved_state(udid: str) -> SavedState:
    """The state file, normalized. Never raises for a file that is damaged."""
    path = state_path(udid)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return SavedState(path, False)
    except OSError as exc:
        return SavedState(path, True, problem=f"it cannot be read: {exc.strerror or exc}")
    except (ValueError, RecursionError) as exc:
        return SavedState(path, True, problem=f"it is not valid JSON: {exc}")
    problem = _state_problem(raw)
    if problem:
        return SavedState(path, True, problem=problem)
    return SavedState(path, True, _normalized_state(udid, raw))


def _is_labels(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _state_problem(raw: Any) -> str | None:
    if not isinstance(raw, dict):
        return "it is not a JSON object"
    if raw.get("schema") != STATE_SCHEMA:
        return f"its schema is {_shown(raw.get('schema'))}, not {STATE_SCHEMA}"
    if not _is_labels(raw.get("disabled")):
        return "its field 'disabled' is not a list of labels"
    if not isinstance(raw.get("previous"), dict):
        return "its field 'previous' is not an object"
    return None


def _normalized_state(udid: str, raw: dict[str, Any]) -> dict[str, Any]:
    previous = {label: _simple(value) for label, value in raw["previous"].items()}
    for label in raw["disabled"]:
        previous.setdefault(label, None)
    given = raw.get("written") if isinstance(raw.get("written"), dict) else {}
    written = {label: given.get(label, label in raw["disabled"]) for label in previous}
    pending = raw.get("pending") if isinstance(raw.get("pending"), dict) else {}
    live = raw.get("live")
    if not (isinstance(live, dict) and _is_labels(live.get("enabled"))
            and _is_labels(live.get("disabled"))):
        live = {}
    status = raw.get("status")
    return {
        "schema": STATE_SCHEMA,
        "udid": udid,
        "profile": raw.get("profile") if isinstance(raw.get("profile"), dict) else None,
        "status": status if status == STATUS_NOT_PERSISTED else STATUS_APPLIED,
        "disabled": sorted(set(raw["disabled"])),
        "previous": previous,
        "written": written,
        "pending": {label: value for label, value in pending.items() if label in previous},
        "live": {key: sorted(set(live.get(key, ()))) for key in ("enabled", "disabled")},
        "applied_at": raw.get("applied_at"),
    }


def read_state(udid: str) -> dict[str, Any] | None:
    """The normalized state, or None when there is no usable file.
    `saved_state` tells the two reasons apart."""
    return saved_state(udid).state


def write_state(udid: str, state: Mapping[str, Any]) -> Path:
    """Replace the state file. Lets `OSError` out."""
    path = state_path(udid)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    replace_file(path, text.encode("utf-8"), 0o600)
    return path


def delete_state(udid: str) -> bool:
    """Remove the state file; False when there was none. Lets `OSError` out."""
    try:
        state_path(udid).unlink()
    except FileNotFoundError:
        return False
    return True


def state_is(udid: str, state: Mapping[str, Any] | None) -> bool:
    """Whether the state file says exactly this. None stands for no file."""
    path = state_path(udid)
    if state is None:
        return not path.exists()
    try:
        return json.loads(path.read_text(encoding="utf-8")) == json.loads(json.dumps(state))
    except (OSError, ValueError):
        return False


def _simple(value: Any) -> Any:
    """An entry as the state file keeps it. A value JSON has no simple form for
    is remembered as no entry."""
    return value if isinstance(value, (bool, int, float, str)) else None


def _same(first: Any, second: Any) -> bool:
    """Same type and same value: the number 1 is not the boolean true."""
    return type(first) is type(second) and first == second


def _holds(entries: Mapping[str, Any], label: str, value: Any) -> bool:
    """Whether the entry is ``value``, where None stands for no entry."""
    return _same(entries.get(label, _NO_ENTRY), _NO_ENTRY if value is None else value)


def changed_labels(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    """The labels whose entry is not the same in both stores, sorted."""
    return sorted(label for label in before.keys() | after.keys()
                  if not _same(before.get(label, _NO_ENTRY), after.get(label, _NO_ENTRY)))


def _ours(state: Mapping[str, Any] | None, entries: Mapping[str, Any], label: str) -> bool:
    """Whether the entry still is what Autonom left there, or asked for."""
    return bool(state) and label in state["previous"] and (
        _holds(entries, label, state["written"][label])
        or (label in state["pending"] and _holds(entries, label, state["pending"][label])))


def recorded_outside_catalog(state: Mapping[str, Any] | None) -> frozenset[str]:
    """The labels a state file names that the present catalog does not list:
    left there by an earlier version, and still Autonom's to undo."""
    if not state:
        return frozenset()
    return frozenset({*state["previous"], *state["live"]["enabled"],
                      *state["live"]["disabled"]}) - CATALOG_LABELS


def names_another_catalog(state: Mapping[str, Any]) -> bool:
    """Whether a state file names a service, category or feature that the present
    catalog does not have. An earlier version wrote it then."""
    profile = state["profile"] or {}
    return bool(recorded_outside_catalog(state)) or any(
        name not in known for field, (known, _word) in _KNOWN_NAMES.items()
        for name in _named(profile, field))


def expected_disabled(state: Mapping[str, Any]) -> frozenset[str]:
    """What a state file says is off: the stored profile, the live changes since,
    and recorded labels that the catalog no longer lists."""
    off = set(resolve(state["profile"])) if state["profile"] is not None else set()
    off.update(label for label in state["disabled"] if label not in CATALOG_LABELS)
    off.update(state["live"]["disabled"])
    return frozenset(off.difference(state["live"]["enabled"]))


def record(udid: str, state: Mapping[str, Any] | None, before: Mapping[str, Any],
           after: Mapping[str, Any], labels: Iterable[str]) -> dict[str, Any]:
    """The state after a command changed ``labels`` in the store.

    The first earlier value of a label is kept, so that several commands in a row
    can be undone in one step. A label that is back at that value is no longer
    recorded. Profile, status and live lists are taken over as they were.
    """
    previous = dict(state["previous"]) if state else {}
    written = dict(state["written"]) if state else {}
    pending = dict(state["pending"]) if state else {}
    for label in labels:
        ours = _ours(state, before, label)
        if _same(before.get(label, _NO_ENTRY), after.get(label, _NO_ENTRY)) and not (
                ours and label in pending):
            continue
        if not ours:
            previous[label] = _simple(before.get(label))
        pending.pop(label, None)
        if _holds(after, label, previous[label]):
            del previous[label]
            written.pop(label, None)
        else:
            written[label] = after.get(label)
    return {
        "schema": STATE_SCHEMA,
        "udid": udid,
        "profile": state["profile"] if state else None,
        "status": state["status"] if state else STATUS_APPLIED,
        "disabled": sorted(label for label in previous if written[label] is True),
        "previous": dict(sorted(previous.items())),
        "written": dict(sorted(written.items())),
        "pending": dict(sorted(pending.items())),
        "live": dict(state["live"]) if state else {"enabled": [], "disabled": []},
        "applied_at": utc_now(),
    }


def _with_records(state: Mapping[str, Any], labels: Iterable[str]) -> dict[str, Any]:
    """The state with the records of ``labels`` and no others."""
    kept = frozenset(labels)
    return {**state,
            "disabled": [label for label in state["disabled"] if label in kept],
            **{key: {label: value for label, value in state[key].items() if label in kept}
               for key in ("previous", "written", "pending")}}


def record_apply(udid: str, state: Mapping[str, Any] | None, profile: Mapping[str, Any],
                 before: Mapping[str, Any], after: Mapping[str, Any],
                 ) -> dict[str, Any] | None:
    """The state after an `apply`, or None when nothing is left to undo.

    Two kinds of record end here: of an entry that somebody else changed since,
    and of a label outside the catalog, whose earlier entry `planned_apply` has
    just put back.
    """
    if state:
        state = _with_records(state, (label for label in state["previous"]
                                      if label in CATALOG_LABELS
                                      and _ours(state, before, label)))
    result = record(udid, state, before, after, CATALOG_LABELS)
    result.update(profile=dict(profile), status=STATUS_APPLIED,
                  live={"enabled": [], "disabled": []})
    return result if result["previous"] else None


def record_live(udid: str, state: Mapping[str, Any] | None, before: Mapping[str, Any],
                after: Mapping[str, Any], *, enabled: Iterable[str] = (),
                disabled: Iterable[str] = ()) -> dict[str, Any]:
    """The state after services were switched in a running simulator."""
    enabled, disabled = frozenset(enabled), frozenset(disabled)
    result = record(udid, state, before, after, sorted(enabled | disabled))
    live = result["live"]
    result["live"] = {
        "enabled": sorted((enabled | set(live["enabled"])) - disabled),
        "disabled": sorted((disabled | set(live["disabled"])) - enabled),
    }
    return result


def record_ahead(udid: str, state: Mapping[str, Any] | None, before: Mapping[str, Any],
                 asked: Mapping[str, Any]) -> dict[str, Any]:
    """The state to write before launchd is asked to turn the store ``before`` into
    ``asked``. Every label that will change is recorded with its earlier entry, so
    whatever ends the command, and whenever launchd carries a call out, `restore`
    finds an entry it can put back."""
    result = record(udid, state, before, before, ())
    for label in changed_labels(before, asked):
        if not _ours(state, before, label):
            result["previous"][label] = _simple(before.get(label))
        result["written"][label] = _simple(before.get(label))
        result["pending"][label] = asked.get(label)
    result["disabled"] = sorted(label for label, value in result["written"].items()
                                if value is True)
    return result


# --- planning a new store ----------------------------------------------------------


class Plan(NamedTuple):
    """What an `apply` does."""

    entries: dict[str, Any]    # the new store
    switch_off: list[str]      # services that are on and go off
    switch_on: list[str]       # services that are off and come on
    expected: frozenset[str]   # what should be off after the next boot
    scope: frozenset[str]      # what the apply answers for


def planned_apply(before: Mapping[str, Any], desired: frozenset[str], off_now: Iterable[str],
                  state: Mapping[str, Any] | None) -> Plan:
    """How to leave exactly ``desired`` off. ``off_now`` is what is off in the
    simulator, ``before`` its store.

    A service that Autonom switched off gets its earlier entry back, any other an
    explicit false. A label that an earlier version recorded and the catalog no
    longer lists gets its earlier entry back in any case: no profile can ask for
    it, and some of them turned out to be services a simulator cannot do without.
    When somebody else changed that entry, it stays, and launchd has to follow it.
    """
    off_now = frozenset(off_now)
    on_again: list[str] = []
    put_back: dict[str, Any] = {}
    for label in (CATALOG_LABELS & (disabled_in(before) | off_now)) - desired:
        if (_ours(state, before, label) and before.get(label) is True
                and state["previous"][label] is not True):
            put_back[label] = state["previous"][label]
        else:
            on_again.append(label)
    outside = recorded_outside_catalog(state)
    put_back_outside = {label: state["previous"][label] for label in outside
                        if _ours(state, before, label)}
    entries = _changed(merged_entries(before, disable=desired, enable=on_again,
                                      restore=put_back), put_back_outside)
    expected = desired | outside.intersection(disabled_in(entries))
    scope = CATALOG_LABELS.union(outside)
    switch_off, switch_on = delta(off_now, expected, scope)
    # What an earlier version wrote acts at the next boot, so it has to go even
    # when the running launchd shows the service as it should be.
    stored_off, stored_on = delta(disabled_in(before), expected, outside)
    return Plan(entries, sorted({*switch_off, *stored_off}), sorted({*switch_on, *stored_on}),
                expected, scope)


class Undo(NamedTuple):
    """What a `restore` does to the store."""

    entries: dict[str, Any]
    skipped: list[str]         # recorded, but changed by somebody else since
    labels: frozenset[str]     # what the restore answers for, in the simulator too


def restored_entries(before: Mapping[str, Any], state: Mapping[str, Any] | None,
                     off_now: Iterable[str] | None = None) -> Undo:
    """Put back every entry the state file records, in the catalog or not. The
    restore answers for all of them: the running launchd may still have one off
    whose entry somebody else has removed.

    With ``off_now``, the labels that are off in the simulator, every other service
    that is off is switched on as well, whoever switched it off: those of the catalog,
    the protected ones and those the state file records.
    """
    previous = state["previous"] if state else {}
    ours = {label: value for label, value in previous.items() if _ours(state, before, label)}
    skipped = previous.keys() - ours.keys()
    entries = _changed(before, ours)
    if off_now is None:
        return Undo(entries, sorted(skipped), frozenset(previous))
    scope = CATALOG_LABELS | PROTECTED_LABELS | previous.keys()
    off = (scope & (disabled_in(entries) | frozenset(off_now))) - ours.keys()
    return Undo(_changed(entries, dict.fromkeys(off, False)), sorted(skipped - off),
                frozenset(scope))


# --- answers for other commands ----------------------------------------------------
#
# `open`, `media add`, `simulator push send` and `doctor` ask whether a service
# is off. They get an answer from the store file or "unknown", never an error.


def service_disabled(udid: str, label: str) -> bool | None:
    """Whether the store disables this service; None when that is unknown.
    Never raises."""
    try:
        return label in disabled_in(read_store(udid))
    except Exception:  # noqa: BLE001 - a side question must not fail the command that asks
        return None


def enable_command(label: str) -> str:
    """The command that switches one service on again."""
    return f"autonom simulator slim enable --value ids={label}"


def service_warning(udid: str, label: str, code: str, effect: str) -> dict[str, Any] | None:
    """A warning for a command that needs a service known to be off, else None.
    ``effect`` says what does not work without it. Never raises."""
    if not service_disabled(udid, label):
        return None
    return {"code": code, "error": f"{label} is switched off on this simulator: {effect}",
            "hint": f"Switch it on with '{enable_command(label)}'.", "service": label}


def doctor_row(udid: str) -> dict[str, Any]:
    """One line about a simulator for `doctor`. Never raises."""
    try:
        summary = summarize(disabled_in(read_store(udid)))
        return {"udid": udid, "slim_state": summary["state"], "disabled": summary["disabled"]}
    except Exception:  # noqa: BLE001 - doctor reports what it can
        return {"udid": udid, "slim_state": "unknown", "disabled": None}


# --- what an app needs -------------------------------------------------------------
#
# `ios_app_scan` collects facts from an app bundle. Each rule names a feature of
# the catalog and the evidence for it; any one condition is enough. A condition
# is a tuple of its kind and arguments, or a tuple of conditions that must hold
# together. The names are Apple's: frameworks and extension points from the SDK
# and the runtime, entitlements from Xcode's list of capabilities. The plug-ins
# are the common Flutter and React Native packages for the same capability.
#
# `share-sheet` has no rule. The sheet is part of UIKit and leaves no trace in a
# build, and a share extension is the other end of it: it shows that the app
# receives, not that it opens the sheet. The document picker is part of UIKit too,
# so `document-picker` is found only in apps that work with File Provider.

SUGGEST_EVIDENCE_CAP = 60

SUGGEST_RULES: tuple[dict[str, Any], ...] = (
    {"feature": "in-app-purchase", "when": (
        ("framework", "StoreKit"),
        ("plugin", "in_app_purchase"),
        ("plugin", "purchases_flutter"),
        ("plugin", "RevenueCat"),
        ("plugin", "RNPurchases"),
        ("plugin", "RNIap"),
    )},
    {"feature": "healthkit", "when": (
        ("framework", "HealthKit"),
        ("framework", "HealthKitUI"),
        ("info_key", "NSHealth"),
        ("plugin", "health"),
        ("entitlement", "com.apple.developer.healthkit"),
    )},
    {"feature": "homekit", "when": (
        ("framework", "HomeKit"),
        ("info_key", "NSHomeKitUsageDescription"),
        ("entitlement", "com.apple.developer.homekit"),
    )},
    {"feature": "icloud", "when": (
        ("framework", "CloudKit"),
        ("entitlement", "com.apple.developer.icloud-container-identifiers"),
        ("entitlement", "com.apple.developer.icloud-services"),
        ("entitlement", "com.apple.developer.ubiquity-container-identifiers"),
        ("entitlement", "com.apple.developer.ubiquity-kvstore-identifier"),
    )},
    {"feature": "contacts", "when": (
        ("framework", "Contacts"),
        ("framework", "ContactsUI"),
        ("info_key", "NSContactsUsageDescription"),
    )},
    {"feature": "calendars", "when": (
        ("framework", "EventKit"),
        ("framework", "EventKitUI"),
        ("info_key", "NSCalendars"),
    )},
    {"feature": "reminders", "when": (
        ("info_key", "NSReminders"),
    )},
    {"feature": "message-ui", "when": (
        ("framework", "MessageUI"),
    )},
    {"feature": "photos", "when": (
        ("framework", "Photos"),
        ("framework", "PhotosUI"),
        ("info_key", "NSPhotoLibrary"),
        ("plugin", "image_picker"),
    )},
    {"feature": "widgetkit", "when": (
        ("framework", "WidgetKit"),
        ("framework", "ActivityKit"),
        ("extension_point", "com.apple.widgetkit-extension"),
        ("info_key", "NSSupportsLiveActivities"),
    )},
    {"feature": "passkit", "when": (
        ("framework", "PassKit"),
        ("entitlement", "com.apple.developer.in-app-payments"),
        ("entitlement", "com.apple.developer.pass-type-identifiers"),
    )},
    {"feature": "mapkit", "when": (
        ("framework", "MapKit"),
    )},
    {"feature": "weatherkit", "when": (
        ("framework", "WeatherKit"),
        ("entitlement", "com.apple.developer.weatherkit"),
    )},
    {"feature": "game-center", "when": (
        ("framework", "GameKit"),
        ("entitlement", "com.apple.developer.game-center"),
    )},
    {"feature": "sirikit", "when": (
        ("framework", "Intents"),
        ("framework", "IntentsUI"),
        ("framework", "AppIntents"),
        ("framework", "Speech"),
        ("info_key", "NSSpeechRecognitionUsageDescription"),
        ("info_key", "NSSiriUsageDescription"),
        ("entitlement", "com.apple.developer.siri"),
        ("extension_point", "com.apple.intents-service"),
        ("extension_point", "com.apple.intents-ui-service"),
        ("extension_point", "com.apple.appintents-extension"),
        ("activity_suffix", "Intent"),
    )},
    {"feature": "core-spotlight", "when": (
        ("framework", "CoreSpotlight"),
        ("extension_point", "com.apple.spotlight.import"),
        ("extension_point", "com.apple.spotlight.index"),
    )},
    {"feature": "universal-links", "when": (
        ("entitlement", "com.apple.developer.associated-domains"),
    )},
    {"feature": "push-notifications", "when": (
        ("entitlement", "aps-environment"),
        ("framework", "UserNotifications"),
        ("framework", "UserNotificationsUI"),
        ("framework", "PushKit"),
        ("plugin", "firebase_messaging"),
        ("background_mode", "remote-notification"),
        ("extension_point", "com.apple.usernotifications.service"),
        ("extension_point", "com.apple.usernotifications.content-extension"),
    )},
    # Linking AuthenticationServices is not enough: many apps use only its sheet for
    # signing in on a web page. An access group alone only shares keychain items
    # between apps of one team. Both together mean stored passwords or passkeys.
    {"feature": "authentication-services", "when": (
        ("entitlement", "com.apple.developer.applesignin"),
        ("entitlement", "com.apple.developer.authentication-services.autofill-credential-provider"),
        ("entitlement_value", "com.apple.developer.associated-domains", "webcredentials:"),
        ("extension_point", "com.apple.authentication-services-credential-provider-ui"),
        (("entitlement", "keychain-access-groups"), ("framework", "AuthenticationServices")),
    )},
    {"feature": "family-controls", "when": (
        ("framework", "FamilyControls"),
        ("framework", "DeviceActivity"),
        ("framework", "ManagedSettings"),
        ("entitlement", "com.apple.developer.family-controls"),
    )},
    {"feature": "app-clips", "when": (
        ("app_clip",),
        ("entitlement", "com.apple.developer.associated-appclip-app-identifiers"),
        ("entitlement", "com.apple.developer.parent-application-identifiers"),
        ("entitlement", "com.apple.developer.on-demand-install-capable"),
    )},
    {"feature": "imessage-apps", "when": (
        ("framework", "Messages"),
        ("extension_point", "com.apple.message-payload-provider"),
    )},
    {"feature": "accessory-setup", "when": (
        ("framework", "AccessorySetupKit"),
    )},
    {"feature": "ad-attribution", "when": (
        ("framework", "AdAttributionKit"),
    )},
    {"feature": "alarmkit", "when": (
        ("framework", "AlarmKit"),
        ("info_key", "NSAlarmKitUsageDescription"),
    )},
    {"feature": "callkit", "when": (
        ("framework", "CallKit"),
        ("framework", "LiveCommunicationKit"),
        ("background_mode", "voip"),
        ("extension_point", "com.apple.callkit.call-directory"),
    )},
    {"feature": "carplay", "when": (
        ("framework", "CarPlay"),
        ("entitlement", "com.apple.developer.playable-content"),
    )},
    {"feature": "document-picker", "when": (
        ("framework", "FileProvider"),
        ("framework", "FileProviderUI"),
        ("extension_point", "com.apple.fileprovider-nonui"),
        ("extension_point", "com.apple.fileprovider-actionsui"),
    )},
    {"feature": "finance-kit", "when": (
        ("framework", "FinanceKit"),
        ("framework", "FinanceKitUI"),
        ("info_key", "NSFinancialDataUsageDescription"),
        ("entitlement", "com.apple.developer.financekit"),
        ("entitlement", "com.apple.developer.financekit.transaction-picker"),
    )},
    {"feature": "foundation-models", "when": (
        ("framework", "FoundationModels"),
        ("entitlement", "com.apple.developer.foundation-model-adapter"),
    )},
    {"feature": "game-controller", "when": (
        ("framework", "GameController"),
    )},
    {"feature": "group-activities", "when": (
        ("framework", "GroupActivities"),
        ("entitlement", "com.apple.developer.group-session"),
    )},
    # Not MediaPlayer: most apps that link it only show what they play themselves.
    {"feature": "musickit", "when": (
        ("framework", "MusicKit"),
        ("info_key", "NSAppleMusicUsageDescription"),
    )},
    {"feature": "sensitive-content", "when": (
        ("framework", "SensitiveContentAnalysis"),
        ("entitlement", "com.apple.developer.sensitivecontentanalysis.client"),
    )},
    {"feature": "shared-with-you", "when": (
        ("framework", "SharedWithYou"),
        ("entitlement", "com.apple.developer.shared-with-you"),
        ("entitlement", "com.apple.developer.shared-with-you.collaboration"),
    )},
    {"feature": "shazamkit", "when": (
        ("framework", "ShazamKit"),
    )},
    {"feature": "translation", "when": (
        ("framework", "Translation"),
    )},
    {"feature": "tv-provider", "when": (
        ("framework", "VideoSubscriberAccount"),
        ("info_key", "NSVideoSubscriberAccountUsageDescription"),
    )},
    {"feature": "watch-connectivity", "when": (
        ("framework", "WatchConnectivity"),
    )},
)


def rules_without_feature() -> list[str]:
    """Features that a rule names and the catalog lacks. Such a rule is skipped,
    so a catalog that is out of step costs a suggestion and not the command; a
    test keeps this list empty."""
    return sorted({rule["feature"] for rule in SUGGEST_RULES} - FEATURE_BY_ID.keys())


def empty_facts() -> dict[str, Any]:
    """The facts about an app in which nothing was found; `ios_app_scan` fills
    them in."""
    return {
        "linked_frameworks": set(),    # system frameworks the binaries link
        "embedded_frameworks": set(),  # frameworks shipped in the bundle
        "info_keys": set(),
        "background_modes": set(),
        "activity_types": set(),
        "extension_points": set(),
        "entitlements": {},
        "app_clip": False,
    }


Found = Iterator[tuple[str, str]]  # (source, detail) of each piece of evidence


def _framework(facts: Mapping[str, Any], name: str) -> Found:
    if name in facts["linked_frameworks"]:
        yield "linked_framework", name
    elif name in facts["embedded_frameworks"]:
        yield "embedded_framework", name


def _plugin(facts: Mapping[str, Any], prefix: str) -> Found:
    # only what the app ships: the system's HealthKit is not the plug-in `health`
    for name in sorted(facts["embedded_frameworks"]):
        if name.lower().startswith(prefix.lower()):
            yield "embedded_framework", name


def _info_key(facts: Mapping[str, Any], prefix: str) -> Found:
    for key in sorted(facts["info_keys"]):
        if key.startswith(prefix):
            yield "info_plist", key


def _entitlement(facts: Mapping[str, Any], name: str) -> Found:
    value = facts["entitlements"].get(name)
    # Xcode leaves an entitlement in place, empty or false, when it is switched off
    if value is not None and value is not False and value not in ("", [], {}):
        yield "entitlements", name


def _entitlement_value(facts: Mapping[str, Any], name: str, prefix: str) -> Found:
    value = facts["entitlements"].get(name)
    items = value if isinstance(value, (list, tuple)) else [value]
    if any(isinstance(item, str) and item.startswith(prefix) for item in items):
        yield "entitlements", f"{name}: {prefix}"


def _background_mode(facts: Mapping[str, Any], mode: str) -> Found:
    if mode in facts["background_modes"]:
        yield "info_plist", f"UIBackgroundModes: {mode}"


def _extension_point(facts: Mapping[str, Any], point: str) -> Found:
    if point in facts["extension_points"]:
        yield "extension", point


def _activity_suffix(facts: Mapping[str, Any], suffix: str) -> Found:
    for activity in sorted(facts["activity_types"]):
        if activity.endswith(suffix):
            yield "info_plist", f"NSUserActivityTypes: {activity}"


def _app_clip(facts: Mapping[str, Any]) -> Found:
    if facts["app_clip"]:
        yield "bundle", "AppClips"


_CONDITIONS: dict[str, Callable[..., Found]] = {
    "framework": _framework,
    "plugin": _plugin,
    "info_key": _info_key,
    "entitlement": _entitlement,
    "entitlement_value": _entitlement_value,
    "background_mode": _background_mode,
    "extension_point": _extension_point,
    "activity_suffix": _activity_suffix,
    "app_clip": _app_clip,
}


def _evidence(facts: Mapping[str, Any], condition: tuple) -> list[tuple[str, str]]:
    if isinstance(condition[0], str):
        kind, *arguments = condition
        return list(_CONDITIONS[kind](facts, *arguments))
    parts = [_evidence(facts, part) for part in condition]
    if not all(parts):
        return []
    return [(parts[0][0][0], " + ".join(part[0][1] for part in parts))]


def suggest_needs(facts: Mapping[str, Any]) -> tuple[list[str], list[dict[str, str]]]:
    """(features the app needs, evidence). The evidence is in the order of the
    rules and names every piece once per feature. Values of entitlements stay
    out of it."""
    evidence: dict[tuple[str, str, str], None] = {}
    for rule in SUGGEST_RULES:
        if rule["feature"] in FEATURE_BY_ID:
            for condition in rule["when"]:
                for source, detail in _evidence(facts, condition):
                    evidence[rule["feature"], source, detail] = None
    need = sorted({feature for feature, _source, _detail in evidence})
    return need, [{"feature": feature, "source": source, "detail": detail}
                  for feature, source, detail in evidence]


def core_features() -> list[str]:
    """The features that need nothing beyond the core services, sorted."""
    return sorted(item for item in FEATURE_BY_ID
                  if feature_labels(item) and feature_labels(item) <= CORE_KEEP.keys())


def suggestion(facts: Mapping[str, Any], *, preset: str = "minimal", name: str | None = None,
               description: str | None = None) -> dict[str, Any]:
    """A profile for the app that ``facts`` describe, with the reasons for it and
    what it would switch off."""
    need, evidence = suggest_needs(facts)
    raw: dict[str, Any] = {"preset": preset, "need": need}
    if name is not None:
        raw["name"] = name
    if description is not None:
        raw["description"] = description
    profile = validate_profile(raw)
    disabled = resolve(profile)
    core = core_features()
    return {
        "need": need,
        "evidence": evidence[:SUGGEST_EVIDENCE_CAP],
        "truncated": max(0, len(evidence) - SUGGEST_EVIDENCE_CAP),
        "already_core": [item for item in need if item in core],
        "profile": profile,
        "estimate": {
            "disabled_labels": len(disabled),
            "kept_for_need": sorted(resolve({"preset": preset}) - disabled),
            "catalog_labels": len(CATALOG_LABELS),
        },
    }
