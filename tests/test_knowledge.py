"""Unit tests for the built-in plain-English process knowledge base."""

from whyslow.knowledge import PROCESS_KNOWLEDGE, explain_process, normalize_process_name


def test_knowledge_base_has_at_least_40_processes() -> None:
    assert len(PROCESS_KNOWLEDGE) >= 40


def test_normalize_process_name() -> None:
    assert normalize_process_name("Chrome.EXE") == "chrome"
    assert normalize_process_name("  vmmemWSL ") == "vmmemwsl"
    assert normalize_process_name("MsMpEng.exe") == "msmpeng"


def test_required_windows_and_dev_processes_explained() -> None:
    required = [
        ("vmmemWSL", "safe"),
        ("SearchIndexer.exe", "caution"),
        ("MsMpEng.exe", "system"),
        ("chrome.exe", "safe"),
        ("Code.exe", "safe"),
        ("node.exe", "safe"),
        ("docker", "safe"),
        ("svchost.exe", "system"),
        ("OneDrive.exe", "safe"),
    ]
    for proc_name, expected_safety in required:
        info = explain_process(proc_name)
        assert info.safety == expected_safety, f"Unexpected safety for {proc_name}"
        assert info.what_it_is
        assert info.why_hungry
        assert info.action_tip


def test_prefix_and_fallback_explanations() -> None:
    py_variant = explain_process("python3.12.exe")
    assert py_variant.key == "python"

    svc_unknown = explain_process("CustomBackupService.exe")
    assert svc_unknown.category == "Background Service"
    assert svc_unknown.safety == "caution"

    app_unknown = explain_process("MyCustomApp.exe")
    assert app_unknown.category == "Application"
    assert "MyCustomApp.exe" in app_unknown.what_it_is
