import os
import uuid
import httpx
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

from services import supabase

BASE_URL = "http://127.0.0.1:8000"

print("=" * 60)
print("RUNNING DEALIFY MONETIZATION SYSTEM TEST SUITE")
print("=" * 60)

# 1. Sign in/up the test user
email = "monetization_test_agent@verival.com"
password = "TestPassword123!"

session = None
try:
    res = supabase.auth.sign_in_with_password({"email": email, "password": password})
    session = res.session
    print("Signed in test user successfully.")
except Exception as e:
    print("Sign in failed, attempting sign up...")
    try:
        res = supabase.auth.sign_up({"email": email, "password": password})
        session = res.session
        print("Signed up test user successfully.")
    except Exception as e2:
        print("Sign up failed:", e2)

if not session:
    print("FATAL: Could not obtain user session. Ensure Supabase auth is working.")
    exit(1)

user_id = session.user.id
access_token = session.access_token
headers = {
    "Authorization": f"Bearer {access_token}",
    "Content-Type": "application/json"
}

# Ensure user row exists in public.users (in case the trigger didn't run or is not deployed yet)
try:
    supabase.table("users").insert({"id": user_id, "credit_balance": 1}).execute()
    print("Provisioned user in public.users with 1 credit.")
except Exception:
    # Already exists or error, let's reset to 1 credit using secure RPC for clean start
    try:
        res = supabase.table("users").select("credit_balance").eq("id", user_id).execute()
        current_bal = res.data[0]["credit_balance"] if res.data else 0
        delta = 1 - current_bal
        supabase.rpc("increment_credits_secure", {
            "user_id": user_id,
            "amount": delta,
            "api_secret": "super_secret_dealify_key_2026"
        }).execute()
        print("Reset test user credit balance to 1 using secure RPC.")
    except Exception as rpc_err:
        print("Warning: Could not reset credit balance using RPC:", rpc_err)

# 2. Query initial credits
print("\n--- 2. Fetching initial credits via GET /api/credits ---")
try:
    res = httpx.get(f"{BASE_URL}/api/credits", headers=headers)
    print("Status:", res.status_code)
    print("Data:", res.json())
    initial_credits = res.json().get("credits", 0)
    assert res.status_code == 200, "Should successfully fetch credits"
except Exception as e:
    print("Error fetching credits:", e)
    initial_credits = 1

# 3. Simulate RevenueCat Webhook Purchase
print("\n--- 3. Simulating RevenueCat Purchase Webhook ---")
webhook_secret = os.getenv("REVENUECAT_WEBHOOK_SECRET", "super_secret_revenuecat_webhook_key_2026")
webhook_headers = {
    "Authorization": f"Bearer {webhook_secret}",
    "Content-Type": "application/json"
}

transaction_id = f"rc_tx_{uuid.uuid4()}"
webhook_payload = {
    "event": {
        "type": "NON_RENEWING_PURCHASE",
        "app_user_id": user_id,
        "product_id": "5_credits_pack",
        "transaction_id": transaction_id
    }
}

try:
    res = httpx.post(f"{BASE_URL}/api/webhooks/revenuecat", json=webhook_payload, headers=webhook_headers)
    print("Webhook Status:", res.status_code)
    print("Webhook Response:", res.json())
    assert res.status_code == 200, "Webhook request should succeed"
    assert res.json().get("status") == "success", "Fulfillment should succeed"
    assert res.json().get("credits_added") == 5, "Should add 5 credits"
except Exception as e:
    print("Webhook request failed:", e)

# Verify credits increased
try:
    res = httpx.get(f"{BASE_URL}/api/credits", headers=headers)
    new_credits = res.json().get("credits", 0)
    print("New Credits Balance:", new_credits)
    assert new_credits == initial_credits + 5, "Balance should have increased by 5"
except Exception as e:
    print("Verification failed:", e)

# 4. Replay Attack Protection Check
print("\n--- 4. Checking Replay Attack Protection (Sending same Tx ID) ---")
try:
    res = httpx.post(f"{BASE_URL}/api/webhooks/revenuecat", json=webhook_payload, headers=webhook_headers)
    print("Webhook Status:", res.status_code)
    print("Webhook Response:", res.json())
    assert res.json().get("status") == "duplicate", "Should recognize duplicate transaction"
except Exception as e:
    print("Replay check failed:", e)

# Verify credits did not increase again
try:
    res = httpx.get(f"{BASE_URL}/api/credits", headers=headers)
    final_credits = res.json().get("credits", 0)
    print("Credits balance after duplicate check:", final_credits)
    assert final_credits == initial_credits + 5, "Balance should NOT have increased again"
except Exception as e:
    print("Final validation failed:", e)

# 5. Price Check Deduction Test
print("\n--- 5. Testing Price Check Credit Deduction ---")
price_check_payload = {
    "item_raw_text": "Samsung Galaxy S22",
    "asking_price": 300.0,
    "currency": "USD",
    "country_location": "USA",
    "image_base64": ""
}

try:
    res = httpx.post(f"{BASE_URL}/api/price-check", json=price_check_payload, headers=headers, timeout=60.0)
    print("Price Check Status:", res.status_code)
    response_data = res.json()
    print("Price Check Response credit_balance:", response_data.get("credit_balance"))
    assert res.status_code == 200, "Price check should succeed"
    assert response_data.get("credit_balance") == final_credits - 1, "Balance should be decremented by 1"
except Exception as e:
    print("Price check test failed:", e)

# 6. Insufficient Credits Test
print("\n--- 6. Testing Insufficient Credits (Setting balance to 0) ---")
try:
    # Get current credits first
    res_credits = httpx.get(f"{BASE_URL}/api/credits", headers=headers)
    current_bal = res_credits.json().get("credits", 0)
    # Deduct current_bal to make it 0 using secure RPC
    supabase.rpc("increment_credits_secure", {
        "user_id": user_id,
        "amount": -current_bal,
        "api_secret": "super_secret_dealify_key_2026"
    }).execute()
    print("Manually set test user credits to 0 using secure RPC.")
except Exception as e:
    print("Failed to manually update credits to 0:", e)

try:
    res = httpx.post(f"{BASE_URL}/api/price-check", json=price_check_payload, headers=headers, timeout=30.0)
    print("Price Check Status (Expect 402):", res.status_code)
    print("Response detail:", res.json())
    assert res.status_code == 402, "Should return 402 Payment Required"
    assert res.json().get("detail") == "insufficient_credits", "Detail should specify insufficient_credits"
except Exception as e:
    print("Insufficient credits check failed:", e)

print("\n" + "=" * 60)
print("TEST SUITE RUN COMPLETED")
print("=" * 60)
