import requests

API_URL = "http://127.0.0.1:8000/hand"

data = {
    "thumb": 90,
    "index": 30,
    "middle": 60,
    "ring": 90,
    "little": 120
}

response = requests.post(API_URL, json=data, timeout=3)

print("Status:", response.status_code)
print("Response:", response.json())