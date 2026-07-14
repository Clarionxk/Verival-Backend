import json
from fastapi.testclient import TestClient
from main import app, get_current_user

# Mock get_current_user to return None (since logging handles failure, it won't block the request)
app.dependency_overrides[get_current_user] = lambda: None

client = TestClient(app)

payload = {
    "item_raw_text": "iPhone 13 128GB",
    "asking_price": 450.0,
    "currency": "USD",
    "country_location": "USA",
    "image_base64": ""
}

print("Sending POST request to /api/price-check...")
try:
    response = client.post("/api/price-check", json=payload)
    print("Status Code:", response.status_code)
    print("Response Body:", response.text)
except Exception as e:
    import traceback
    print("Exception during route request:")
    traceback.print_exc()
