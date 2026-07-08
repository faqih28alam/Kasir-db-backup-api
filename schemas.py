from pydantic import BaseModel


class ClientCreate(BaseModel):
    client_id: str
    password: str


class LoginRequest(BaseModel):
    client_id: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class BackupInfo(BaseModel):
    filename: str
    size: int
    created_at: str


class ClientOut(BaseModel):
    client_id: str
    created_at: str
