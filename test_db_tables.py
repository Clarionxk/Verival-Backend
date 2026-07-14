import os
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

from services import supabase

print("Testing database table queries...")
for table_name in ["users", "profiles", "price_check_sessions"]:
    try:
        res = supabase.table(table_name).select("*").limit(1).execute()
        print(f"Table '{table_name}' exists! Data snippet: {res.data}")
    except Exception as e:
        print(f"Table '{table_name}' does not exist or error: {e}")
