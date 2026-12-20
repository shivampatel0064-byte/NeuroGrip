"""RehabFlex exercise-category model: safe loading, prediction and clinical safety rules.

The model is a scikit-learn RandomForest trained on SYNTHETIC demo data. It is decision
support for a therapist, never an automatic prescription.
"""
import csv
import pickle
import re
import warnings
from functools import lru_cache

from django.conf import settings

from .models import REVIEW_LABEL

# our field name  ->  column name the model was trained with
FEATURE_MAP = {
    "flexion_score_0_4": "flexion",
    "extension_score_0_4": "extension",
    "thumb_opposition_score_0_4": "thumb_opposition",
    "abduction_score_0_4": "abduction",
    "adduction_score_0_4": "adduction",
    "movement_control_score_0_4": "movement_control",
    "active_rom_degrees_demo_only": "active_rom",
    "pain_score_0_10_demo_only": "pain",
    "fatigue_score_0_10_demo_only": "fatigue",
    "clinician_clearance_demo_flag": "clearance",
    "contraindication_demo_flag": "contraindication",
}
LABEL_COLUMN = "recommended_exercise_category_demo_label"

PAIN_REVIEW_THRESHOLD = 8      # in the demo data every record with pain >= 8 is "review required"
LOW_CONFIDENCE = 0.50


class ModelUnavailable(Exception):
    """The model file/libraries are missing, unsafe, or don't match what the app expects."""


class _RestrictedUnpickler(pickle.Unpickler):
    """Only allow scikit-learn / numpy classes. Blocks os.system, subprocess, eval, etc."""

    def find_class(self, module, name):
        if module.split(".")[0] in ("sklearn", "numpy"):
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"blocked global {module}.{name}")


def load_model(path):
    try:
        with open(path, "rb") as fh:
            model = _RestrictedUnpickler(fh).load()
    except FileNotFoundError:
        raise ModelUnavailable(f"model file not found: {path}")
    except ImportError as exc:
        raise ModelUnavailable(f"scikit-learn/numpy not installed ({exc})")
    except (pickle.UnpicklingError, AttributeError, EOFError, ValueError) as exc:
        raise ModelUnavailable(f"could not load model safely: {exc}")
    names = list(getattr(model, "feature_names_in_", []))
    if not hasattr(model, "predict_proba") or not names or any(n not in FEATURE_MAP for n in names):
        raise ModelUnavailable("model does not have the expected features")
    return model


@lru_cache(maxsize=1)
def get_model():
    return load_model(settings.ML_MODEL_PATH)


def raw_predict_many(model, features_list):
    """Pure model output for many records at once: [(label, {class: probability}), ...]."""
    import numpy as np

    x = np.array([[float(f[FEATURE_MAP[n]]) for n in model.feature_names_in_] for f in features_list])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # "X has no feature names" noise
        proba = model.predict_proba(x)
    out = []
    for row in proba:
        probs = {str(c): float(p) for c, p in zip(model.classes_, row)}
        out.append((max(probs, key=probs.get), probs))
    return out


def raw_predict(model, features):
    """Pure model output for one record: (label, {class: probability})."""
    return raw_predict_many(model, [features])[0]


def safety_reasons(features):
    reasons = []
    if features["contraindication"]:
        reasons.append("A contraindication is flagged.")
    if not features["clearance"]:
        reasons.append("Clinician clearance has not been given.")
    if features["pain"] >= PAIN_REVIEW_THRESHOLD:
        reasons.append(f"Pain is {PAIN_REVIEW_THRESHOLD}/10 or higher.")
    return reasons


def predict(features):
    """Model suggestion with hard safety rules applied on top.

    Any safety reason forces 'Clinician_Review_Required', whatever the model says.
    """
    raw_label, probs = raw_predict(get_model(), features)
    reasons = safety_reasons(features)
    label = REVIEW_LABEL if reasons else raw_label
    confidence = probs.get(label, 0.0)
    return {
        "label": label,
        "raw_label": raw_label,
        "confidence": confidence,
        "probabilities": probs,
        "safety_reasons": reasons,
        "low_confidence": confidence < LOW_CONFIDENCE,
    }


# ---------------------------------------------------------------- helpers
def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def exercises_for_label(label):
    """Active library exercises whose name matches the model label, e.g.
    'Finger_Flexion_Extension' matches 'Finger Flexion & Extension'."""
    from .models import Exercise

    wanted = _norm(label)
    return [e for e in Exercise.objects.filter(is_active=True) if _norm(e.name) == wanted]


def read_demo_csv(limit=None, start=0):
    """Rows of the synthetic demo dataset as (features, label)."""
    rows = []
    with open(settings.ML_DEMO_DATA_PATH, newline="") as fh:
        for i, row in enumerate(csv.DictReader(fh)):
            if i < start:
                continue
            if limit is not None and len(rows) >= limit:
                break
            feats = {FEATURE_MAP[k]: float(row[k]) for k in FEATURE_MAP}
            rows.append((feats, row[LABEL_COLUMN]))
    return rows
