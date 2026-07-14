import httpx
import os
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

from services import supabase

email = "test_agent_debug@verival.com"
password = "Password123!"

print("Signing in/up test user...")
session = None
try:
    # Try sign in
    res = supabase.auth.sign_in_with_password({"email": email, "password": password})
    session = res.session
    print("Signed in successfully.")
except Exception as e:
    print("Sign in failed, trying sign up...", e)
    try:
        res = supabase.auth.sign_up({"email": email, "password": password})
        session = res.session
        print("Signed up successfully.")
    except Exception as e2:
        print("Sign up failed too:", e2)

if not session:
    print("Could not obtain session.")
    # Try using a mock bypass if we can, but let's see if we got it
    exit(1)

access_token = session.access_token
print("Obtained access token.")

headers = {
    "Authorization": f"Bearer {access_token}",
    "Content-Type": "application/json"
}

payload = {
    "item_raw_text": "iPhone 13 128GB",
    "asking_price": 450.0,
    "currency": "USD",
    "country_location": "USA",
    "image_base64": ""
}

print("Sending request to http://127.0.0.1:8000/api/price-check...")
try:
    response = httpx.post("http://127.0.0.1:8000/api/price-check", json=payload, headers=headers, timeout=60.0)
    print("Status Code:", response.status_code)
    print("Response:")
    print(response.text)
except Exception as e:
    print("HTTP Request failed:", e)
