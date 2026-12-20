"""
RehabFlex synthetic-data ML demo.
IMPORTANT: This trains on fabricated examples and labels. It is NOT a clinically
validated model and must not be used to recommend treatment to real patients.
"""
import pandas as pd
import joblib

from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report

DATA_PATH = "rehabflex_synthetic_training_data.csv"
MODEL_PATH = "rehabflex_demo_model.joblib"

df = pd.read_csv(DATA_PATH)

feature_columns = [
    "flexion_score_0_4",
    "extension_score_0_4",
    "thumb_opposition_score_0_4",
    "abduction_score_0_4",
    "adduction_score_0_4",
    "movement_control_score_0_4",
    "active_rom_degrees_demo_only",
    "pain_score_0_10_demo_only",
    "fatigue_score_0_10_demo_only",
    "clinician_clearance_demo_flag",
    "contraindication_demo_flag",
]
target_column = "recommended_exercise_category_demo_label"

X = df[feature_columns]
y = df[target_column]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

model = RandomForestClassifier(
    n_estimators=200,
    random_state=42,
    class_weight="balanced"
)
model.fit(X_train, y_train)

pred = model.predict(X_test)
print("Demo-only test accuracy:", round(accuracy_score(y_test, pred), 3))
print(classification_report(y_test, pred, zero_division=0))

joblib.dump({"model": model, "feature_columns": feature_columns}, MODEL_PATH)
print(f"Saved demo model to {MODEL_PATH}")

# Example prediction using made-up values, for software testing only.
sample = pd.DataFrame([{
    "flexion_score_0_4": 2,
    "extension_score_0_4": 2,
    "thumb_opposition_score_0_4": 3,
    "abduction_score_0_4": 3,
    "adduction_score_0_4": 3,
    "movement_control_score_0_4": 3,
    "active_rom_degrees_demo_only": 45,
    "pain_score_0_10_demo_only": 2,
    "fatigue_score_0_10_demo_only": 3,
    "clinician_clearance_demo_flag": 1,
    "contraindication_demo_flag": 0,
}])[feature_columns]

print("Synthetic example prediction:", model.predict(sample)[0])
print("Reminder: this output is a software demo, not a medical recommendation.")
