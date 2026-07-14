import json
import os
from dotenv import load_dotenv
load_dotenv()

from agents import AgentManager

manager = AgentManager()
print("Initialized AgentManager.")

# Dummy inputs
input_text = "iPhone 13 128GB"
country_location = "USA"
asking_price = 450.0
currency = "USD"
image_base64 = ""
serper_data = json.dumps([
    {"title": "iPhone 13 128GB - eBay", "link": "https://ebay.com", "snippet": "Buy iPhone 13 128GB for $400 - $500"},
    {"title": "Apple iPhone 13 - Amazon", "link": "https://amazon.com", "snippet": "Apple iPhone 13 128GB, fully unlocked - $450"}
])

import asyncio

print("Running price check...")
try:
    result = asyncio.run(manager.run_price_check(
        input_text=input_text,
        country_location=country_location,
        asking_price=asking_price,
        currency=currency,
        image_base64=image_base64,
        serper_data=serper_data
    ))
    print("Result:")
    print(result)
except Exception as e:
    import traceback
    print("Error during price check:")
    traceback.print_exc()
