import os
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

from services import supabase

print("Fetching a user...")
try:
    # Let's try to query the price_check_sessions to see if there are any existing sessions with valid user_ids
    res = supabase.table("price_check_sessions").select("user_id").limit(1).execute()
    print("Sessions select result:", res)
    if res.data:
        valid_user_id = res.data[0]["user_id"]
        print("Found valid user_id from sessions:", valid_user_id)
    else:
        # Let's try to query auth users, but usually we can't do that with anon key.
        # Let's see if there's any other table or if we can get a user from the 'users' table or similar if it exists
        try:
            res_users = supabase.table("users").select("id").limit(1).execute()
            print("Users select result:", res_users)
            if res_users.data:
                valid_user_id = res_users.data[0]["id"]
                print("Found valid user_id from users table:", valid_user_id)
            else:
                print("No users found.")
        except Exception as ue:
            print("Could not query users table:", ue)
except Exception as e:
    import traceback
    print("Error:")
    traceback.print_exc()
