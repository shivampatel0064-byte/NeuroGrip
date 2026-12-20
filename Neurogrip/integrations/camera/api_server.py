
from fastapi import FastAPI
from pydantic import BaseModel
import time

app = FastAPI(title="RehabFlex Hand Control API")

class HandCommand(BaseModel):
    thumb: float = 90
    index: float = 90
    middle: float = 90
    ring: float = 90
    little: float = 90

latest_command = {
    "thumb": 90,
    "index": 90,
    "middle": 90,
    "ring": 90,
    "little": 90,
    "updated_at": time.time()
}

@app.get("/")
def home():
    return {"status": "RehabFlex API is running"}

@app.post("/hand")
def update_hand(command: HandCommand):
    global latest_command

    latest_command = {
        "thumb": max(0, min(180, command.thumb)),
        "index": max(0, min(180, command.index)),
        "middle": max(0, min(180, command.middle)),
        "ring": max(0, min(180, command.ring)),
        "little": max(0, min(180, command.little)),
        "updated_at": time.time()
    }

    return {
        "status": "success",
        "command": latest_command
    }

@app.get("/hand")
def get_hand():
    return latest_command

