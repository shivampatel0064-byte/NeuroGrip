
from pathlib import Path

import joblib
import pandas as pd

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import json
import urllib.request
import urllib.error
from pydantic import BaseModel


# --------------------------------
# 1. Initialize FastAPI
# --------------------------------

app = FastAPI(
    title="RehabFlex ML API",
    description="Demo API for rehabilitation exercise category prediction",
    version="1.0.0"
)

# --------------------------------
# 2. Configure CORS
# --------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Development only
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------
# 3. Define model path
# --------------------------------

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = (
    BASE_DIR.parent
    / "model"
    / "model"
    / "rehabflex_demo_model.joblib"
)


# --------------------------------
# 4. Load trained ML model
# --------------------------------

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"Trained model not found at: {MODEL_PATH}"
    )

model = joblib.load(MODEL_PATH)

print("RehabFlex ML model loaded successfully!")


# --------------------------------
# 5. Define patient input schema
# --------------------------------

class PatientAssessment(BaseModel):

    flexion_score_0_4: int = Field(ge=0, le=4)
    extension_score_0_4: int = Field(ge=0, le=4)

    thumb_opposition_score_0_4: int = Field(ge=0, le=4)
    abduction_score_0_4: int = Field(ge=0, le=4)
    adduction_score_0_4: int = Field(ge=0, le=4)

    movement_control_score_0_4: int = Field(ge=0, le=4)

    active_rom_degrees_demo_only: float = Field(ge=0)

    pain_score_0_10_demo_only: int = Field(ge=0, le=10)
    fatigue_score_0_10_demo_only: int = Field(ge=0, le=10)

    clinician_clearance_demo_flag: int = Field(ge=0, le=1)
    contraindication_demo_flag: int = Field(ge=0, le=1)


# --------------------------------
# 6. Home route
# --------------------------------

@app.get("/")
def home():

    return {
        "message": "RehabFlex ML API is running",
        "model_loaded": True
    }


# --------------------------------
# 7. Health check
# --------------------------------

@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "model_loaded": model is not None
    }


# --------------------------------
# 8. Prediction endpoint
# --------------------------------

@app.post("/predict")
def predict_exercise(patient: PatientAssessment):

    try:

        # Convert input into dictionary
        patient_data = patient.model_dump()

        # Preserve the exact training feature order
        input_df = pd.DataFrame(
            [patient_data],
            columns=[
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
                "contraindication_demo_flag"
            ]
        )

        # Generate prediction
        prediction = model.predict(input_df)[0]

        # Return probabilities if supported
        probabilities = {}

        if hasattr(model, "predict_proba"):

            scores = model.predict_proba(input_df)[0]

            probabilities = {
                str(label): round(float(score), 4)
                for label, score in zip(model.classes_, scores)
            }

        return {
            "prediction": str(prediction),
            "class_probabilities": probabilities,
            "demo_only": True,
            "clinical_warning": (
                "This is an experimental model trained on synthetic "
                "data. It must not be used to prescribe exercises "
                "or make clinical decisions."
            )
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Prediction failed: {str(error)}"
        )


    # ---------- OLLAMA AI INTEGRATION ----------

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "llama3.2:3b"


class AIChatRequest(BaseModel):
    message: str


@app.post("/ask")
def ask_ai(request: AIChatRequest):

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": """
                You are the AI analysis assistant for RehabFlex,
                an AI-assisted rehabilitation glove project.

                You can:
                - Explain ML predictions.
                - Summarize assessment data.
                - Compare historical assessment records when provided.
                - Help analyze project data.
                - Draft project documentation and reports.

                Important rules:
                - Never invent patient data or assessment results.
                - Do not claim that the system diagnoses or cures diseases.
                - Do not independently prescribe treatment.
                - Clearly state when information is insufficient.
                - Recommend qualified clinician review for patient-specific
                  treatment decisions.
                """
            },
            {
                "role": "user",
                "content": request.message
            }
        ],
        "stream": False
    }

    try:
        data = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(
            OLLAMA_URL,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        with urllib.request.urlopen(req, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))

        return {
            "reply": result["message"]["content"]
        }

    except urllib.error.URLError as error:
        return {
            "error": f"Ollama connection failed: {error}"
        }

    except Exception as error:
        return {
            "error": str(error)
        }

# Hardware movement endpoints were deliberately removed from this archival
# FastAPI service. The Django application is the single hardware gateway:
# POST /api/hardware/servo/ and POST /api/hardware/servos/.
