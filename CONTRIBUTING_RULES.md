# Contributing Rules to WhySlow

WhySlow's plain-English process knowledge base and cross-platform disk cache scanner are driven by human-readable YAML files—no Python required!

- **Process explanations:** `src/whyslow/rules/processes.yaml`
- **Disk cache targets:** `src/whyslow/rules/caches.yaml`
- **Local personal overrides (auto-loaded):** `~/.whyslow/rules/*.yaml`

---

## Add a Process Rule in 5 Lines of YAML

Use the lowercase base process name (without `.exe`) as the key. Valid `safety` values are `safe`, `caution`, or `system`.

```yaml
processes:
  mytool:
    friendly_name: "My Dev Tool"
    category: "Dev Tool"
    what_it_is: "Background build watcher for My Dev Tool."
    why_hungry: "Keeps a file watcher and in-memory index active."
    safety: "safe"
    action_tip: "Close the My Dev Tool window or run `mytool stop` when idle."
```

## Add a Cross-Platform Cache Rule in 5 Lines of YAML

Supported path variables: `~`, `$HOME`, `$LOCALAPPDATA`, `$APPDATA`, `$TEMP`, `$TMP`, `$XDG_CACHE_HOME`.
Supported `platforms`: `windows`, `darwin`, `linux`, or `all`.

```yaml
categories:
  my_tool_cache:
    label: "My Tool Build Cache"
    safety: "safe"
    description: "Re-creatable download cache for My Tool."

system_caches:
  - category: "my_tool_cache"
    reason: "My Tool global cache"
    platforms: ["all"]
    paths: ["~/.cache/mytool", "$LOCALAPPDATA/mytool/cache"]
```

---

## Testing Your Custom Rules Locally

1. Create `~/.whyslow/rules/custom.yaml` with your `processes:` or `system_caches:` snippet.
2. Verify immediately:

```bash
whyslow explain mytool
whyslow scan --dry-run
```

3. To contribute to the built-in community ruleset, add your entry to `src/whyslow/rules/processes.yaml` or `src/whyslow/rules/caches.yaml`, run `uv run pytest -v`, and open a Pull Request!
