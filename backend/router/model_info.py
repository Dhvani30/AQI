"""Registry status endpoint."""
from fastapi import APIRouter, HTTPException
import sys
from pathlib import Path
ML_DIR = Path(__file__).resolve().parents[2] / "ml"
if str(ML_DIR) not in sys.path: sys.path.insert(0, str(ML_DIR))
from registry import get_champion, list_versions, version_dir
import json

router = APIRouter(prefix="/api/model", tags=["model"])

@router.get("/info")
def model_info():
    champion = get_champion()
    if champion is None:
        raise HTTPException(status_code=503, detail="No champion model is registered")
    metrics_path = version_dir(champion["version"]) / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    return {"champion_version": champion["version"],
            "training_date": champion.get("trained_at"),
            "data_range": champion.get("data_range"),
            "validation_metrics": metrics.get("validation_selection", champion.get("validation_metrics", {})),
            "test_metrics": metrics.get("test", champion.get("test_metrics", {})),
            "versions": list_versions()}
