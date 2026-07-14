from pydantic import BaseModel
from typing import Optional, List

class PriceCheckPayload(BaseModel):
    item_raw_text: str
    asking_price: float
    currency: str
    country_location: str
    image_base64: Optional[str] = None

class ChatMessage(BaseModel):
    role: str
    content: str

class NegotiationPayload(BaseModel):
    messages: List[ChatMessage]
    item_name: str
    asking_price: float
    currency: str
    location: str
    fair_min: float
    fair_max: float
    seller_type: str

class ScanImagePayload(BaseModel):
    image_base64: str
