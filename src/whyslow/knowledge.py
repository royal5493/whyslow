"""Plain-English process knowledge base loaded from curated & user YAML rulesets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from whyslow.rules_loader import ProcessRule, SafetyLevel, load_process_rules


@dataclass(frozen=True)
class ProcessInfo:
    """Plain-English explanation and safety guidance for a system process."""

    key: str
    friendly_name: str
    category: str
    what_it_is: str
    why_hungry: str
    safety: SafetyLevel
    action_tip: str


def _rule_to_info(rule: ProcessRule) -> ProcessInfo:
    return ProcessInfo(
        key=rule.key,
        friendly_name=rule.friendly_name,
        category=rule.category,
        what_it_is=rule.what_it_is,
        why_hungry=rule.why_hungry,
        safety=rule.safety,
        action_tip=rule.action_tip,
    )


def reload_process_knowledge(user_rules_dir: Path | None = None) -> dict[str, ProcessInfo]:
    """Load process explanations from built-in YAML + optional `~/.whyslow/rules/*.yaml`."""
    loaded = load_process_rules(user_rules_dir=user_rules_dir)
    return {key: _rule_to_info(rule) for key, rule in loaded.items()}


# Keys are lowercase base names (without .exe) for fast, case-insensitive lookup.
PROCESS_KNOWLEDGE: dict[str, ProcessInfo] = reload_process_knowledge()


def normalize_process_name(name: str) -> str:
    """Normalize a process name (lowercase, strip trailing `.exe`)."""
    cleaned = name.strip().lower()
    if cleaned.endswith(".exe"):
        cleaned = cleaned[:-4]
    return cleaned


def explain_process(
    name: str,
    *,
    knowledge: dict[str, ProcessInfo] | None = None,
) -> ProcessInfo:
    """Look up a plain-English explanation for any process name.

    Matches exact normalized names first, then prefix matches (e.g., `python3.12` -> `python`),
    and falls back to a helpful generic explanation so no process is left unexplained.
    """
    kb = PROCESS_KNOWLEDGE if knowledge is None else knowledge
    norm = normalize_process_name(name)
    if norm in kb:
        return kb[norm]

    # Prefix / variant matching (e.g., python3.12, docker-buildx, ollama_llama_server)
    for key, info in kb.items():
        if norm.startswith(key) and (len(norm) == len(key) or norm[len(key)] in ("-", "_", ".", " ", "3", "2")):
            return info

    # Heuristic fallback for Windows services / unknown user apps
    if "service" in norm or "svc" in norm or "host" in norm or "broker" in norm:
        return ProcessInfo(
            key=norm,
            friendly_name=name,
            category="Background Service",
            what_it_is=f"Background system or application service (`{name}`).",
            why_hungry="Background services occasionally spike CPU/RAM during updates, indexing, or sync.",
            safety="caution",
            action_tip="Check which installed app owns this service before stopping it.",
        )

    return ProcessInfo(
        key=norm,
        friendly_name=name,
        category="Application",
        what_it_is=f"User-installed application or background helper (`{name}`).",
        why_hungry="Active workloads, open windows, or cached data are keeping it in memory.",
        safety="caution",
        action_tip="Save any open work in this app before closing it if you don't currently need it.",
    )
