import os
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

from services import log_session, supabase

print("Supabase URL:", os.getenv("SUPABASE_URL"))
print("Supabase client initialized:", supabase is not None)

try:
    print("Attempting to log a test session...")
    result = log_session(
        user_id="e951a268-68b8-4d3a-a6db-4862119a4b91", # Existing user ID
        input_text="Test Item",
        target_country="USA",
        asking_price=100.0,
        calculated_min=90.0,
        calculated_max=110.0,
        verdict="FAIR_PRICE",
        links=[]
    )
    print("Insertion succeeded. Result:", result)
except Exception as e:
    import traceback
    print("Error logging session:")
    traceback.print_exc()
