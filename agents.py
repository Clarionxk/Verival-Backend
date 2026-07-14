import os
import json
import httpx
import logging

class AgentManager:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            logging.warning("GEMINI_API_KEY is not set.")

    async def run_price_check(self, input_text: str, country_location: str, asking_price: float, currency: str, image_base64: str, serper_data: str):
        if not self.api_key:
            return {"error": "GEMINI_API_KEY not configured"}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent?key={self.api_key}"

        system_instruction = """
        You are an expert multi-agent AI system acting as three specialist agents:
        1. **Vision Analyst**: Examines the provided image (if any) to evaluate the condition, wear, tear, or modifications of the item.
        2. **Market Auditor**: Evaluates local market price points from the search results, filtering out irrelevant listings or outlier pricing.
        3. **Deal Strategist**: Calculates the fair market range (min and max prices), determines the deal verdict (GOOD_DEAL, FAIR_PRICE, OVERPRICED, or SUSPECT_LOW), and drafts a tailored negotiation script.

        You must execute their reasoning sequentially and output the final result in the exact JSON format requested.
        """

        prompt = f"""
        Evaluate this deal details:
        - Item Name: {input_text}
        - Asking Price: {asking_price} {currency}
        - Target Country: {country_location}

        Market search data (Serper.dev results):
        {serper_data}

        If an image is attached:
        Analyze the image condition (wear, tear, damage, modifications) and incorporate this condition in the evaluation. If no image is attached, assume standard condition.

        Calculate:
        1. `calculated_fair_min`: Minimum fair market price in {currency} (number).
        2. `calculated_fair_max`: Maximum fair market price in {currency} (number).
        3. `verdict`: One of "GOOD_DEAL", "FAIR_PRICE", "OVERPRICED", "SUSPECT_LOW".
           - GOOD_DEAL: Asking price is significantly below the market average/midpoint.
           - FAIR_PRICE: Asking price is within the reasonable market range.
           - OVERPRICED: Asking price is significantly above the market range.
           - SUSPECT_LOW: Asking price is abnormally low, indicating a potential scam.
        4. `negotiation_script`: A short, practical script/advice for the buyer to negotiate a better deal.
        5. `marketplace_comparison`: A list of 3-5 similar items found in the search results. Each item must have:
           - "platform": Platform name (e.g., eBay, Amazon, etc.)
           - "title": Clean title of the listing
           - "price": Price string (e.g. "$450")
           - "link": Direct link to the listing URL

        Output MUST be strictly JSON format matching this schema:
        {{
          "calculated_fair_min": float,
          "calculated_fair_max": float,
          "verdict": "GOOD_DEAL" | "FAIR_PRICE" | "OVERPRICED" | "SUSPECT_LOW",
          "negotiation_script": "string",
          "marketplace_comparison": [
            {{
              "platform": "string",
              "title": "string",
              "price": "string",
              "link": "string"
            }}
          ]
        }}
        """

        contents = []
        parts = [{"text": prompt}]

        if image_base64:
            # Clean base64 string if it contains data URL prefix
            if "," in image_base64:
                image_base64 = image_base64.split(",")[1]
            parts.append({
                "inlineData": {
                    "mimeType": "image/jpeg",
                    "data": image_base64
                }
            })

        contents.append({
            "parts": parts
        })

        payload = {
            "contents": contents,
            "generationConfig": {
                "responseMimeType": "application/json"
            },
            "systemInstruction": {
                "parts": [{"text": system_instruction}]
            }
        }

        primary_model = "gemini-3.5-flash"
        fallback_model = "gemini-2.5-flash"

        async with httpx.AsyncClient() as client:
            # 1. Try primary model
            primary_url = f"https://generativelanguage.googleapis.com/v1beta/models/{primary_model}:generateContent?key={self.api_key}"
            try:
                response = await client.post(primary_url, json=payload, timeout=3.0)
                if response.status_code == 200:
                    result = response.json()
                    text_output = result["candidates"][0]["content"]["parts"][0]["text"]
                    return text_output.strip()
                elif response.status_code not in [503, 429, 500]:
                    return {"error": f"Model API error: {response.status_code} - {response.text}"}
                else:
                    logging.warning(f"Primary model {primary_model} failed with status {response.status_code}. Retrying with fallback {fallback_model}...")
            except Exception as e:
                logging.warning(f"Primary model {primary_model} call failed with error: {e}. Retrying with fallback {fallback_model}...")

            # 2. Try fallback model
            fallback_url = f"https://generativelanguage.googleapis.com/v1beta/models/{fallback_model}:generateContent?key={self.api_key}"
            try:
                response = await client.post(fallback_url, json=payload, timeout=30.0)
                if response.status_code == 200:
                    result = response.json()
                    text_output = result["candidates"][0]["content"]["parts"][0]["text"]
                    return text_output.strip()
                return {"error": f"Fallback Model API error: {response.status_code} - {response.text}"}
            except Exception as e:
                return {"error": f"Fallback Model call failed: {repr(e)}"}
