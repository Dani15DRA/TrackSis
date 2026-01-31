# ml/model_loader_mejorado.py
import os
import joblib

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
ART_DIR = os.getenv("ML_ART_DIR", os.path.join(BASE_DIR, "ml_artifacts"))

_MODEL_P10 = _MODEL_P50 = _MODEL_P90 = _PREPROCESSOR = None

def _path(name: str) -> str:
    return os.path.join(ART_DIR, name)

def _load(name: str):
    path = _path(name)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"No existe el modelo: {path}. Entrena con: python -m ml.train_eta_mejorado"
        )
    return joblib.load(path)

def get_models_mejorados():
    global _MODEL_P10, _MODEL_P50, _MODEL_P90, _PREPROCESSOR
    if _MODEL_P10 is None: _MODEL_P10 = _load("eta_p10_mejorado.joblib")
    if _MODEL_P50 is None: _MODEL_P50 = _load("eta_p50_mejorado.joblib")
    if _MODEL_P90 is None: _MODEL_P90 = _load("eta_p90_mejorado.joblib")
    if _PREPROCESSOR is None: _PREPROCESSOR = _load("preprocessor.joblib")
    return _MODEL_P10, _MODEL_P50, _MODEL_P90, _PREPROCESSOR

def models_mejorados_ready() -> bool:
    return all(os.path.exists(_path(n)) for n in 
              ("eta_p10_mejorado.joblib", "eta_p50_mejorado.joblib", 
               "eta_p90_mejorado.joblib", "preprocessor.joblib"))