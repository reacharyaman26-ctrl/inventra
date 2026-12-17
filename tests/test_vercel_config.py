"""Deployment configuration regression checks for Vercel Services."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_vercel_backend_uses_native_fastapi_runtime_not_container():
    config = json.loads((ROOT / "vercel.json").read_text())
    backend = config["services"]["backend"]
    assert backend["framework"] == "fastapi"
    assert backend["entrypoint"] == "backend/main.py"
    assert backend.get("runtime") != "container"
    assert "excludeFiles" in backend["functions"]["backend/main.py"]
    assert any(rule["source"] == "/api/(.*)" and
               rule["destination"]["service"] == "backend"
               for rule in config["rewrites"])


def test_root_requirements_cover_native_fastapi_upload_runtime():
    requirements = (ROOT / "requirements.txt").read_text().lower()
    for dependency in ("fastapi", "python-multipart", "pandas", "numpy", "scipy", "openpyxl", "xlrd"):
        assert dependency in requirements
