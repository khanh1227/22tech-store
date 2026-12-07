"""Request/response Pydantic schemas for auth and profile endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AuthRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)
    phone: Optional[str] = None


class AuthLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    full_name: str
    email: str
    phone: Optional[str]
    role: str
    staff_role_id: Optional[str] = None
    staff_role_code: Optional[str] = None
    permissions: List[str] = []
    status: str
    email_verified_at: Optional[datetime] = None


class AuthTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class AuthRegisterOut(UserOut):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class VerifyEmailConfirmRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class PasswordForgotRequest(BaseModel):
    email: EmailStr


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=256)


class MessageOut(BaseModel):
    message: str


class ProfilePatch(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=20)


class AddressInput(BaseModel):
    recipient_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=5, max_length=20)
    full_address: str = Field(min_length=5)
    province_code: Optional[str] = Field(default=None, max_length=32)
    is_default: bool = False


class AddressPatch(BaseModel):
    recipient_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, min_length=5, max_length=20)
    full_address: Optional[str] = Field(default=None, min_length=5)
    province_code: Optional[str] = Field(default=None, max_length=32)
    is_default: Optional[bool] = None


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    recipient_name: str
    phone: str
    full_address: str
    province_code: Optional[str] = None
    is_default: bool


class AddressListOut(BaseModel):
    items: List[AddressOut]
