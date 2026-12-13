import os
import json
import logging
from services import call_openrouter

class AgentManager:
    def __init__(self):
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        if not self.api_key:
            logging.warning("OPENROUTER_API_KEY is not set.")

    async def run_price_check(self, input_text: str, country_location: str, asking_price: float, currency: str, image_base64: str, serper_data: str):
        system_instruction = """You are an expert multi-agent AI system acting as three specialist agents:
1. **Vision Analyst**: Examines the provided image (if any) to evaluate the condition, wear, tear, or modifications of the item.
2. **Market Auditor**: Evaluates local market price points from the search results, filtering out irrelevant listings or outlier pricing.
3. **Deal Strategist**: Calculates the fair market range (min and max prices), determines the deal verdict (GOOD_DEAL, FAIR_PRICE, OVERPRICED, or SUSPECT_LOW), and drafts a tailored negotiation script.

You must execute their reasoning sequentially and output the final result in the exact JSON format requested.
"""

        prompt = f"""Evaluate this deal details:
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

        messages = [
            {"role": "system", "content": system_instruction}
        ]

        if image_base64:
            if not image_base64.startswith("data:"):
                img_url = f"data:image/jpeg;base64,{image_base64}"
            else:
                img_url = image_base64
            user_content = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": img_url}}
            ]
        else:
            user_content = prompt

        messages.append({"role": "user", "content": user_content})

        result = await call_openrouter(messages, response_format={"type": "json_object"}, timeout=45.0)
        if "error" in result:
            return result

        content = result.get("content", "")
        return content.strip()
