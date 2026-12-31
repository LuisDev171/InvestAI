"""Input and output contracts for account authentication."""
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    display_name: str
    role: str
    is_active: bool


class TokenPair(BaseModel):
    """Only the short-lived access token is exposed to browser JavaScript."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 900
    user: UserRead


class AccountEmailRequest(BaseModel):
    email: EmailStr


class AccountTokenRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class AccountActionResponse(BaseModel):
    message: str
