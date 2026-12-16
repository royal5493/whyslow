"""Unit tests for WhySlow YAML ruleset loader and user rule overrides."""

from __future__ import annotations

from pathlib import Path

from whyslow.knowledge import PROCESS_KNOWLEDGE, explain_process, reload_process_knowledge
from whyslow.rules_loader import (
    expand_cache_path,
    load_cache_rules,
    load_process_rules,
    resolve_system_cache_targets,
)


def test_builtin_process_yaml_has_65_plus_cross_platform_entries() -> None:
    rules = load_process_rules(user_rules_dir=Path("/nonexistent-whyslow-rules"))
    assert len(rules) >= 65
    # Verify Windows, macOS, and Linux entries are all present
    for key in ("vmmemwsl", "msmpeng", "kernel_task", "windowserver", "mds_stores", "systemd-journald", "gnome-shell", "ollama"):
        assert key in rules, f"Expected '{key}' in built-in processes.yaml"


def test_builtin_cache_yaml_covers_windows_macos_linux() -> None:
    cats, sys_caches = load_cache_rules(user_rules_dir=Path("/nonexistent-whyslow-rules"))
    for cat in (
        "stale_node_modules",
        "python_venvs",
        "pip_uv_cache",
        "huggingface_cache",
        "ollama_models",
        "pkg_manager_caches",
        "macos_dev_caches",
        "linux_pkg_caches",
        "windows_temp",
    ):
        assert cat in cats, f"Missing category '{cat}' in caches.yaml"
    assert len(sys_caches) >= 15

    win_targets = resolve_system_cache_targets(platform_key="windows", only_existing=False)
    mac_targets = resolve_system_cache_targets(platform_key="darwin", only_existing=False)
    lin_targets = resolve_system_cache_targets(platform_key="linux", only_existing=False)

    assert any("ollama" in str(p).lower() for _, p, _, _ in win_targets)
    assert any("deriveddata" in str(p).lower() for _, p, _, _ in mac_targets)
    assert any("homebrew" in str(p).lower() for _, p, _, _ in mac_targets)
    assert any("flatpak" in str(p).lower() or "apt" in str(p).lower() for _, p, _, _ in lin_targets)


def test_user_custom_yaml_rules_auto_loaded_and_override(tmp_path: Path) -> None:
    user_yaml = tmp_path / "custom.yaml"
    user_yaml.write_text(
        """
processes:
  mycustomdaemon:
    friendly_name: "My Custom Daemon"
    category: "Custom"
    what_it_is: "A user-defined background worker."
    why_hungry: "Indexes custom project assets."
    safety: "safe"
    action_tip: "Run `mycustomdaemon stop`."

categories:
  my_custom_cache:
    label: "My Custom Cache"
    safety: "safe"
    description: "Custom tool cache."

system_caches:
  - category: "my_custom_cache"
    reason: "Custom cache dir"
    platforms: ["all"]
    paths:
      - "~/.my_custom_cache"
""",
        encoding="utf-8",
    )

    # Also write a malformed YAML file to ensure graceful skipping
    (tmp_path / "broken.yaml").write_text(":::invalid: [yaml", encoding="utf-8")

    kb = reload_process_knowledge(user_rules_dir=tmp_path)
    assert "mycustomdaemon" in kb
    info = explain_process("mycustomdaemon.exe", knowledge=kb)
    assert info.friendly_name == "My Custom Daemon"
    assert info.safety == "safe"

    cats, _ = load_cache_rules(user_rules_dir=tmp_path)
    assert "my_custom_cache" in cats
    targets = resolve_system_cache_targets(user_rules_dir=tmp_path, only_existing=False)
    assert any(cat == "my_custom_cache" for cat, _, _, _ in targets)


def test_expand_cache_path_variables() -> None:
    expanded = expand_cache_path("~/.cache/huggingface/hub")
    assert expanded is not None
    assert str(Path.home()) in str(expanded)
    assert len(PROCESS_KNOWLEDGE) >= 65
