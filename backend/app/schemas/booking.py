from pydantic import BaseModel
from typing import Optional, Union
from uuid import UUID
from datetime import date

class ProductSimple(BaseModel):
    id: UUID
    title: str
    image_url: Optional[str] = None
    price_per_day: Optional[float] = None
    city: Optional[str] = None
    gps_tracking_enabled: bool = False

    class Config:
        from_attributes = True

class UserSimple(BaseModel):
    id: UUID
    first_name: str
    last_name: str
    avatar_url: Optional[str] = None

    class Config:
        from_attributes = True

class BookingCreate(BaseModel):
    product_id: Union[UUID, str]
    start_date: date
    end_date: date
    delivery_option: str = "Pick-up"
    notes: Optional[str] = None
    is_bargain: Optional[bool] = False
    offered_daily_rate: Optional[float] = None
    bargain_notes: Optional[str] = None

class BookingStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None
    bargain_response: Optional[str] = None

class BookingOut(BaseModel):
    id: UUID
    product_id: UUID
    renter_id: UUID
    owner_id: UUID
    start_date: date
    end_date: date
    total_days: int
    daily_rate: float
    subtotal: float
    security_deposit: float
    delivery_fee: float
    total_amount: float
    status: str
    delivery_option: str
    notes: Optional[str] = None

    # Bargain / Negotiation fields
    is_bargain: bool = False
    original_daily_rate: Optional[float] = None
    offered_daily_rate: Optional[float] = None
    bargain_status: Optional[str] = None
    bargain_notes: Optional[str] = None

    # GPS Tracking Snapshot (extra 7% owner system fee)
    gps_tracking_enabled: bool = False
    gps_fee_rate: float = 0.0
    gps_fee_amount: float = 0.0

    # Joined relations for easy UI display
    product: Optional[ProductSimple] = None
    renter: Optional[UserSimple] = None
    owner: Optional[UserSimple] = None

    class Config:
        from_attributes = True
