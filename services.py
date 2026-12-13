import os
import httpx
import json
from supabase import create_client, Client
from dotenv import load_dotenv

from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

from typing import Optional

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SERPER_API_KEY = os.getenv("SERPER_API_KEY")

supabase: Optional[Client] = None
if SUPABASE_URL and SUPABASE_KEY:
    supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

async def search_serper(query: str, location: str) -> dict:
    if not SERPER_API_KEY:
        return {"error": "Serper API key not configured"}
    
    url = "https://google.serper.dev/search"
    payload = {
        "q": query,
        "gl": location.lower()[:2] if len(location) >= 2 else "us" # Simple approximation
    }
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=headers)
        if response.status_code == 200:
            return response.json()
        return {"error": f"Failed to fetch: {response.status_code}"}

def log_session(user_id: str, input_text: str, target_country: str, asking_price: float,
                      calculated_min: float, calculated_max: float, verdict: str, links: list):
    if not supabase:
        print("Supabase client not initialized. Skipping session log.")
        return None
        
    data, count = supabase.table("price_check_sessions").insert({
        "user_id": user_id,
        "input_text": input_text,
        "target_country": target_country,
        "user_asking_price": asking_price,
        "calculated_fair_min": calculated_min,
        "calculated_fair_max": calculated_max,
        "verdict_status": verdict,
        "serper_source_links": links
    }, returning="minimal").execute()
    return data

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")

async def call_openrouter(messages: list, response_format: dict = None, timeout: float = 30.0) -> dict:
    import logging
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return {"error": "OPENROUTER_API_KEY is not configured in .env"}

    model = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": "https://verival-api.chopnplay.online",
        "X-Title": "Verival",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "messages": messages,
    }
    if response_format:
        payload["response_format"] = response_format

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, json=payload, headers=headers, timeout=timeout)
            if response.status_code == 200:
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                return {"content": content}
            else:
                logging.error(f"OpenRouter error: {response.status_code} - {response.text}")
                return {"error": f"OpenRouter API error {response.status_code}: {response.text}"}
        except Exception as e:
            logging.error(f"OpenRouter request failed: {e}")
            return {"error": f"OpenRouter request failed: {repr(e)}"}

async def analyze_image_ocr(image_base64: str) -> dict:
    prompt = """Analyze this image of a product, listing, or invoice. Extract:
1. The name/description of the item (be specific, include brand and model if possible, keep it short).
2. The asking price (a number only). If not present, return null.
3. The currency code (3 letters, e.g. USD, EGP, EUR). Default to USD if not found.
4. The country location (e.g. Egypt, USA, Germany) if any clues exist, otherwise null.

Output strictly as JSON in this format:
{
  "item_name": "name",
  "asking_price": 100.0,
  "currency": "USD",
  "location": "location"
}
"""
    if not image_base64.startswith("data:"):
        image_url = f"data:image/jpeg;base64,{image_base64}"
    else:
        image_url = image_base64

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_url}}
            ]
        }
    ]

    result = await call_openrouter(messages, response_format={"type": "json_object"})
    if "error" in result:
        return result

    content = result.get("content", "")
    try:
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()
        return json.loads(content.strip())
    except Exception as e:
        return {"error": f"Failed to parse model output: {e}. Raw content: {content}"}

async def run_negotiate_chat(messages: list, item_name: str, asking_price: float, currency: str,
                             location: str, fair_min: float, fair_max: float, seller_type: str) -> dict:
    system_instruction = f"""You are roleplaying as the seller of an item.
Item: {item_name}
Your original asking price: {asking_price} {currency}
Location: {location}
Seller Personality: {seller_type} (e.g. stubborn, urgent, or reasonable)

The user is the buyer trying to negotiate the price down.
Keep your response concise, realistic, and stay strictly in character as a human seller. Do not reveal that you are an AI.
The true fair market range of the item is between {fair_min} and {fair_max} {currency}, but you don't know that explicitly unless the buyer presents solid facts.
If the seller type is 'urgent', you are more likely to agree to a lower price quickly.
If 'stubborn', you will fight hard for your asking price and bring up excuses.
If 'reasonable', you are polite and open to meeting in the middle.

Also, calculate a hidden "feedback" for the user. Constructively critique their negotiation strategy in 1-2 sentences. 
Explain what they did well or how they can improve (e.g. "Good job referencing market values, but try pointing out potential repair costs to lower the price further").

Output strictly as JSON in this format:
{{
  "reply": "Seller's reply text",
  "feedback": "Feedback tip for the buyer"
}}
"""

    formatted_messages = [{"role": "system", "content": system_instruction}]
    for msg in messages:
        role = getattr(msg, "role", "user")
        content = getattr(msg, "content", "")
        formatted_messages.append({"role": role, "content": content})

    result = await call_openrouter(formatted_messages, response_format={"type": "json_object"})
    if "error" in result:
        return result

    content = result.get("content", "")
    try:
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()
        return json.loads(content.strip())
    except Exception as e:
        return {"error": f"Failed to parse negotiation output: {e}. Raw content: {content}"}

def get_user_credits(user_id: str) -> int:
    if not supabase:
        print("Supabase client not initialized. Defaulting credits to 0.")
        return 0
    try:
        res = supabase.table("users").select("credit_balance").eq("id", user_id).execute()
        if res.data and len(res.data) > 0:
            return res.data[0]["credit_balance"]
    except Exception as e:
        import logging
        logging.error(f"Error fetching credits: {e}")
    return 0

def deduct_credit(user_id: str) -> int:
    if not supabase:
        print("Supabase client not initialized. Skipping deduction.")
        return 0
    try:
        # Call the secure RPC function to decrement credit by 1
        supabase.rpc("increment_credits_secure", {
            "user_id": user_id,
            "amount": -1,
            "api_secret": os.getenv("CREDITS_RPC_SECRET")
        }).execute()
        
        # Return new balance
        return get_user_credits(user_id)
    except Exception as e:
        import logging
        logging.error(f"Error deducting credit: {e}")
        return 0
