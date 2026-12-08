from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def normalize_phone(value: str) -> str:
    import phonenumbers

    try:
        phone = phonenumbers.parse(value, None)
    except phonenumbers.NumberParseException as exc:
        raise ValueError("Enter a valid phone number in international format.") from exc
    if not phonenumbers.is_valid_number(phone):
        raise ValueError("Enter a valid phone number in international format.")
    return phonenumbers.format_number(phone, phonenumbers.PhoneNumberFormat.E164)


def validate_password_strength(value: str) -> str:
    if len(value) < 12 or len(value) > 128:
        raise ValueError("Password must be between 12 and 128 characters.")
    if not any(char.islower() for char in value):
        raise ValueError("Password must include a lowercase letter.")
    if not any(char.isupper() for char in value):
        raise ValueError("Password must include an uppercase letter.")
    if not any(char.isdigit() for char in value):
        raise ValueError("Password must include a number.")
    if not any(not char.isalnum() for char in value):
        raise ValueError("Password must include a symbol.")
    return value


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=160)
    email: EmailStr
    phone_number: str = Field(min_length=8, max_length=32)
    password: str

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Full name is required.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return normalize_phone(value)

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        return validate_password_strength(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    expected_role: str | None = Field(default=None, max_length=20)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
