import json
import logging
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import os
from models import PriceCheckPayload, NegotiationPayload, ScanImagePayload
from services import search_serper, log_session, supabase, analyze_image_ocr, run_negotiate_chat, get_user_credits, deduct_credit
from agents import AgentManager

app = FastAPI(title="Verival AI Pricing API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent_manager = AgentManager()

async def get_current_user(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid or missing Authorization header")
    
    token = authorization.split(" ")[1]
    try:
        user_response = supabase.auth.get_user(token)
        if not user_response or not user_response.user:
            raise HTTPException(status_code=401, detail="Invalid token")
        return user_response.user.id
    except Exception as e:
        logging.error(f"Auth error: {e}")
        raise HTTPException(status_code=401, detail="Invalid token")

@app.post("/api/price-check")
async def price_check(payload: PriceCheckPayload, user_id: str = Depends(get_current_user)):
    # 0. Verify user has enough credits
    credits = get_user_credits(user_id)
    if credits <= 0:
        raise HTTPException(status_code=402, detail="insufficient_credits")

    try:
        # 1. Search Serper for market data
        serper_results = await search_serper(payload.item_raw_text, payload.country_location)
        if "error" in serper_results:
            raise HTTPException(status_code=500, detail="Insufficient market data found or Serper error")
        
        # Extract snippets and links to feed to CrewAI
        organic_results = serper_results.get("organic", [])
        if not organic_results:
            raise HTTPException(status_code=404, detail="No relevant market data found for this item.")
            
        serper_data_str = json.dumps(organic_results[:5]) # Top 5 results to save context

        # 2. Run CrewAI Pipeline
        crew_result_str = await agent_manager.run_price_check(
            input_text=payload.item_raw_text,
            country_location=payload.country_location,
            asking_price=payload.asking_price,
            currency=payload.currency,
            image_base64=payload.image_base64 or "",
            serper_data=serper_data_str
        )
        
        if isinstance(crew_result_str, dict) and "error" in crew_result_str:
             raise HTTPException(status_code=500, detail=crew_result_str["error"])

        # Parse the JSON output from the Deal Strategist
        try:
             result_text = str(crew_result_str)
             if "```json" in result_text:
                 result_text = result_text.split("```json")[1].split("```")[0].strip()
             
             final_analysis = json.loads(result_text)
        except Exception as e:
             logging.error(f"Failed to parse CrewAI output: {e}. Output was: {crew_result_str}")
             final_analysis = {
                 "calculated_fair_min": payload.asking_price * 0.9,
                 "calculated_fair_max": payload.asking_price * 1.1,
                 "verdict": "FAIR_PRICE",
                 "negotiation_script": "Failed to parse AI response. Use your best judgment.",
                 "marketplace_comparison": []
             }

        # 3. Log to Supabase
        links = [{"title": res.get("title"), "link": res.get("link")} for res in organic_results[:5]]
        
        try:
            log_session(
                user_id=user_id,
                input_text=payload.item_raw_text,
                target_country=payload.country_location,
                asking_price=payload.asking_price,
                calculated_min=final_analysis.get("calculated_fair_min", 0),
                calculated_max=final_analysis.get("calculated_fair_max", 0),
                verdict=final_analysis.get("verdict", "UNKNOWN"),
                links=links
            )
        except Exception as log_error:
            logging.error(f"Failed to log session to Supabase: {log_error}")

        # 4. Deduct credit after success
        new_balance = deduct_credit(user_id)

        # 5. Return to Frontend
        return {
            "status": "success",
            "data": final_analysis,
            "evidence": links,
            "credit_balance": new_balance
        }

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        logging.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/scan-image")
async def scan_image(payload: ScanImagePayload, user_id: str = Depends(get_current_user)):
    try:
        result = await analyze_image_ocr(payload.image_base64)
        if "error" in result:
            raise HTTPException(status_code=500, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/negotiate")
async def negotiate(payload: NegotiationPayload, user_id: str = Depends(get_current_user)):
    try:
        result = await run_negotiate_chat(
            messages=payload.messages,
            item_name=payload.item_name,
            asking_price=payload.asking_price,
            currency=payload.currency,
            location=payload.location,
            fair_min=payload.fair_min,
            fair_max=payload.fair_max,
            seller_type=payload.seller_type
        )
        if "error" in result:
            raise HTTPException(status_code=500, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

PRODUCT_CREDITS_MAP = {
    "5_credits_pack": 5,
    "10_credits_pack": 10,
    "50_credits_pack": 50
}

REVENUECAT_WEBHOOK_SECRET = os.getenv("REVENUECAT_WEBHOOK_SECRET")
CREDITS_RPC_SECRET = os.getenv("CREDITS_RPC_SECRET")
if not REVENUECAT_WEBHOOK_SECRET:
    logging.warning("REVENUECAT_WEBHOOK_SECRET is not set — all RevenueCat webhooks will be rejected.")
if not CREDITS_RPC_SECRET:
    logging.warning("CREDITS_RPC_SECRET is not set — all credit grants and deductions will fail.")

@app.get("/api/credits")
async def get_credits(user_id: str = Depends(get_current_user)):
    credits = get_user_credits(user_id)
    return {"credits": credits}

@app.post("/api/webhooks/revenuecat")
async def revenuecat_webhook(
    payload: dict,
    authorization: str = Header(None)
):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header")
        
    token = authorization.split(" ")[1] if " " in authorization else authorization
    if token != REVENUECAT_WEBHOOK_SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized webhook request")
        
    event = payload.get("event", {})
    event_type = event.get("type")
    
    if event_type != "NON_RENEWING_PURCHASE":
        return {"status": "ignored", "reason": f"Event type {event_type} is not handled"}
        
    app_user_id = event.get("app_user_id")
    product_id = event.get("product_id")
    transaction_id = event.get("transaction_id")
    
    if not app_user_id or not product_id or not transaction_id:
        raise HTTPException(status_code=400, detail="Missing required fields in payload")

    # Never grant credits for unknown product IDs (previously fell back to 5 silently)
    credits_to_add = PRODUCT_CREDITS_MAP.get(product_id)
    if credits_to_add is None:
        logging.warning(f"Webhook for unknown product_id {product_id} ignored")
        return {"status": "ignored", "reason": f"Unknown product_id {product_id}"}
        
    # Replay protection
    try:
        supabase.table("processed_transactions").insert({
            "transaction_id": transaction_id,
            "user_id": app_user_id,
            "product_id": product_id,
            "credits_added": credits_to_add
        }, returning="minimal").execute()
    except Exception as e:
        logging.warning(f"Transaction {transaction_id} already processed or duplicate: {e}")
        return {"status": "duplicate", "transaction_id": transaction_id}
        
    try:
        supabase.rpc("increment_credits_secure", {
            "user_id": app_user_id,
            "amount": credits_to_add,
            "api_secret": CREDITS_RPC_SECRET
        }).execute()
    except Exception as e:
        logging.error(f"Failed to increment credits for user {app_user_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to increment credit balance")
        
    return {"status": "success", "credits_added": credits_to_add, "user_id": app_user_id}


LEGAL_DIR = os.path.join(os.path.dirname(__file__), "legal")

@app.get("/legal/privacy")
async def privacy_policy():
    return FileResponse(
        os.path.join(LEGAL_DIR, "privacy.html"),
        media_type="text/html",
    )

@app.get("/legal/terms")
async def terms_of_use():
    return FileResponse(
        os.path.join(LEGAL_DIR, "terms.html"),
        media_type="text/html",
    )

