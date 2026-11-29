"""Small file based registry for India AQI model packages."""
from __future__ import annotations
import json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / "ml" / "model_registry"
REGISTRY_PATH = REGISTRY_DIR / "registry.json"
VERSIONS_DIR = REGISTRY_DIR / "versions"

def _read():
    if not REGISTRY_PATH.exists():
        return {"schema_version": 1, "champion": None, "previous_champion": None, "versions": []}
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))

def _write(data):
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    tmp = REGISTRY_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(REGISTRY_PATH)

def list_versions():
    return sorted(_read()["versions"], key=lambda r: int(r["version"][1:]))

def get_champion():
    data = _read()
    version = data.get("champion")
    return next((r for r in data["versions"] if r["version"] == version), None)

def version_dir(version):
    return VERSIONS_DIR / str(version)

def register_candidate(source_dir, metadata=None):
    """Copy a complete model package into the next version and mark candidate."""
    source_dir = Path(source_dir)
    if not source_dir.is_dir():
        raise FileNotFoundError(source_dir)
    data = _read()
    numbers = [int(r["version"][1:]) for r in data["versions"]]
    version = f"v{max(numbers, default=0) + 1:03d}"
    dest = version_dir(version)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_dir, dest)
    record = {"version": version, "status": "candidate", "path": str(dest.relative_to(ROOT)).replace("\\", "/"), **(metadata or {})}
    data["versions"].append(record)
    _write(data)
    return record

def set_status(version, status, reasons=None):
    data = _read()
    rec = next((r for r in data["versions"] if r["version"] == version), None)
    if rec is None: raise KeyError(version)
    rec["status"] = status
    if reasons is not None: rec["decision_reasons"] = list(reasons)
    _write(data)
    return rec

def promote(version):
    data = _read()
    rec = next((r for r in data["versions"] if r["version"] == version), None)
    if rec is None: raise KeyError(version)
    old = data.get("champion")
    if old and old != version:
        oldrec = next(r for r in data["versions"] if r["version"] == old)
        oldrec["status"] = "previous_champion"
        data["previous_champion"] = old
    rec["status"] = "champion"
    data["champion"] = version
    _write(data)
    return rec

def rollback():
    data = _read()
    target = data.get("previous_champion")
    if not target:
        candidates = [r for r in data["versions"] if r.get("status") == "previous_champion"]
        target = candidates[-1]["version"] if candidates else None
    if not target: raise RuntimeError("No previous champion is available")
    current = data.get("champion")
    if current:
        next(r for r in data["versions"] if r["version"] == current)["status"] = "rolled_back"
    next(r for r in data["versions"] if r["version"] == target)["status"] = "champion"
    data["champion"], data["previous_champion"] = target, current
    _write(data)
    return next(r for r in data["versions"] if r["version"] == target)
