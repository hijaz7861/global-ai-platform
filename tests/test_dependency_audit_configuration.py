"""Guard the CI security audit against silently omitting optional runtime dependencies."""
from pathlib import Path


def test_ci_dependency_audit_includes_core_and_optional_storage_requirements():
    audit_inputs = Path("requirements-audit.txt").read_text(encoding="utf-8")
    workflow = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "-r requirements.txt" in audit_inputs
    assert "-r requirements-storage.txt" in audit_inputs
    assert "pip-audit -r requirements-audit.txt" in workflow
