"""YAML ruleset loader for WhySlow built-in and user-defined process & cache rules."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

SafetyLevel = Literal["safe", "caution", "system"]
VALID_SAFETY_LEVELS = frozenset({"safe", "caution", "system"})
VALID_CACHE_SAFETY_LEVELS = frozenset({"safe", "caution"})

BUILTIN_RULES_DIR = Path(__file__).resolve().parent / "rules"
DEFAULT_USER_RULES_DIR = Path.home() / ".whyslow" / "rules"


@dataclass(frozen=True)
class ProcessRule:
    """Normalized process knowledge rule loaded from YAML."""

    key: str
    friendly_name: str
    category: str
    what_it_is: str
    why_hungry: str
    safety: SafetyLevel
    action_tip: str


@dataclass(frozen=True)
class CacheCategoryRule:
    """Disk cache category metadata loaded from YAML."""

    key: str
    label: str
    safety: str
    description: str


@dataclass(frozen=True)
class SystemCacheRule:
    """Platform-scoped global cache directory target loaded from YAML."""

    category: str
    reason: str
    platforms: tuple[str, ...]
    paths: tuple[str, ...]
    clear_contents_only: bool = True


def current_platform_key() -> str:
    """Return normalized platform identifier: 'windows', 'darwin', or 'linux'."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def _safe_load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping safely; return empty dict on parse/IO errors."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"[whyslow] warning: skipping invalid YAML rule file {path}: {exc}", file=sys.stderr)
        return {}
    return raw if isinstance(raw, dict) else {}


def _iter_user_rule_files(user_rules_dir: Path | None) -> list[Path]:
    """Return sorted user YAML files from `~/.whyslow/rules/` (if present)."""
    target_dir = DEFAULT_USER_RULES_DIR if user_rules_dir is None else Path(user_rules_dir)
    if not target_dir.is_dir():
        return []
    files = [
        p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in (".yaml", ".yml")
    ]
    return sorted(files, key=lambda p: p.name.lower())


def _parse_process_entries(data: dict[str, Any], out: dict[str, ProcessRule]) -> None:
    """Merge valid `processes` entries from a parsed YAML document into `out`."""
    entries = data.get("processes")
    if not isinstance(entries, dict):
        return
    for raw_key, meta in entries.items():
        if not isinstance(raw_key, str) or not isinstance(meta, dict):
            continue
        key = raw_key.strip().lower()
        if key.endswith(".exe"):
            key = key[:-4]
        if not key:
            continue

        friendly_name = str(meta.get("friendly_name") or raw_key).strip()
        category = str(meta.get("category") or "Application").strip()
        what_it_is = str(meta.get("what_it_is") or meta.get("description") or "").strip()
        why_hungry = str(meta.get("why_hungry") or "Active workload or cached data in memory.").strip()
        raw_safety = str(meta.get("safety") or "caution").strip().lower()
        safety: SafetyLevel = raw_safety if raw_safety in VALID_SAFETY_LEVELS else "caution"  # type: ignore[assignment]
        action_tip = str(meta.get("action_tip") or meta.get("tip") or "Save work before closing.").strip()

        if not what_it_is:
            continue

        out[key] = ProcessRule(
            key=key,
            friendly_name=friendly_name,
            category=category,
            what_it_is=what_it_is,
            why_hungry=why_hungry,
            safety=safety,
            action_tip=action_tip,
        )


def load_process_rules(
    *,
    builtin_file: Path | None = None,
    user_rules_dir: Path | None = None,
) -> dict[str, ProcessRule]:
    """Load built-in `processes.yaml` and overlay any user rules from `~/.whyslow/rules/*.yaml`."""
    rules: dict[str, ProcessRule] = {}

    builtin_path = builtin_file or (BUILTIN_RULES_DIR / "processes.yaml")
    if builtin_path.is_file():
        _parse_process_entries(_safe_load_yaml(builtin_path), rules)

    for user_file in _iter_user_rule_files(user_rules_dir):
        _parse_process_entries(_safe_load_yaml(user_file), rules)

    return rules


def _parse_cache_doc(
    data: dict[str, Any],
    categories: dict[str, CacheCategoryRule],
    system_caches: list[SystemCacheRule],
) -> None:
    """Merge valid `categories` and `system_caches` entries from a parsed YAML document."""
    raw_cats = data.get("categories")
    if isinstance(raw_cats, dict):
        for raw_key, meta in raw_cats.items():
            if not isinstance(raw_key, str) or not isinstance(meta, dict):
                continue
            key = raw_key.strip().lower()
            if not key:
                continue
            label = str(meta.get("label") or key).strip()
            raw_safety = str(meta.get("safety") or "safe").strip().lower()
            safety = raw_safety if raw_safety in VALID_CACHE_SAFETY_LEVELS else "caution"
            description = str(meta.get("description") or "").strip()
            categories[key] = CacheCategoryRule(
                key=key,
                label=label,
                safety=safety,
                description=description,
            )

    raw_caches = data.get("system_caches")
    if isinstance(raw_caches, list):
        for entry in raw_caches:
            if not isinstance(entry, dict):
                continue
            category = str(entry.get("category") or "").strip().lower()
            reason = str(entry.get("reason") or "").strip()
            raw_paths = entry.get("paths")
            if not category or not reason or not isinstance(raw_paths, list):
                continue
            paths = tuple(str(p).strip() for p in raw_paths if isinstance(p, str) and p.strip())
            if not paths:
                continue
            raw_platforms = entry.get("platforms") or ["all"]
            if isinstance(raw_platforms, str):
                raw_platforms = [raw_platforms]
            platforms = tuple(
                str(pl).strip().lower() for pl in raw_platforms if isinstance(pl, str) and pl.strip()
            ) or ("all",)
            clear_contents_only = bool(entry.get("clear_contents_only", True))
            system_caches.append(
                SystemCacheRule(
                    category=category,
                    reason=reason,
                    platforms=platforms,
                    paths=paths,
                    clear_contents_only=clear_contents_only,
                )
            )


def load_cache_rules(
    *,
    builtin_file: Path | None = None,
    user_rules_dir: Path | None = None,
) -> tuple[dict[str, CacheCategoryRule], list[SystemCacheRule]]:
    """Load built-in `caches.yaml` and overlay any user rules from `~/.whyslow/rules/*.yaml`."""
    categories: dict[str, CacheCategoryRule] = {}
    system_caches: list[SystemCacheRule] = []

    builtin_path = builtin_file or (BUILTIN_RULES_DIR / "caches.yaml")
    if builtin_path.is_file():
        _parse_cache_doc(_safe_load_yaml(builtin_path), categories, system_caches)

    for user_file in _iter_user_rule_files(user_rules_dir):
        _parse_cache_doc(_safe_load_yaml(user_file), categories, system_caches)

    return categories, system_caches


def expand_cache_path(raw_path: str) -> Path | None:
    """Expand `~` and cross-platform env vars (`$LOCALAPPDATA`, `$TEMP`, `$XDG_CACHE_HOME`, etc.)."""
    home = Path.home()
    env_defaults = {
        "HOME": str(home),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")),
        "APPDATA": os.environ.get("APPDATA", str(home / "AppData" / "Roaming")),
        "TEMP": os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp",
        "TMP": os.environ.get("TMP") or os.environ.get("TEMP") or "/tmp",
        "XDG_CACHE_HOME": os.environ.get("XDG_CACHE_HOME", str(home / ".cache")),
    }
    expanded = raw_path.strip()
    for var, value in env_defaults.items():
        expanded = expanded.replace(f"${var}", value).replace(f"${{{var}}}", value)
    if not expanded:
        return None
    return Path(expanded).expanduser()


def resolve_system_cache_targets(
    *,
    platform_key: str | None = None,
    user_rules_dir: Path | None = None,
    only_existing: bool = True,
) -> list[tuple[str, Path, str, bool]]:
    """Return deduplicated `(category, path, reason, clear_contents_only)` tuples for this OS."""
    plat = (platform_key or current_platform_key()).lower()
    categories, cache_rules = load_cache_rules(user_rules_dir=user_rules_dir)

    seen: set[str] = set()
    targets: list[tuple[str, Path, str, bool]] = []
    for rule in cache_rules:
        if "all" not in rule.platforms and plat not in rule.platforms:
            continue
        if rule.category not in categories:
            continue
        for raw_path in rule.paths:
            path = expand_cache_path(raw_path)
            if path is None:
                continue
            try:
                key = str(path.resolve()).lower()
            except OSError:
                key = str(path).lower()
            if key in seen:
                continue
            if only_existing and not path.is_dir():
                continue
            seen.add(key)
            targets.append((rule.category, path, rule.reason, rule.clear_contents_only))
    return targets
