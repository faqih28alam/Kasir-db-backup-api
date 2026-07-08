from typing import Annotated

from dotenv import load_dotenv

load_dotenv()

import os

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

import storage
from auth import create_token, get_current_client, hash_password, verify_password
from db import get_conn, init_db
from limiter import limiter
from schemas import BackupInfo, ChangePasswordRequest, ClientCreate, ClientOut, LoginRequest, TokenOut

ADMIN_SECRET = os.getenv("ADMIN_SECRET", "")

app = FastAPI(title="Backup Kasir API", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


def require_admin(x_admin_key: Annotated[str, Header()] = "") -> None:
    if not ADMIN_SECRET or x_admin_key != ADMIN_SECRET:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


@app.post("/admin/clients", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
def create_client(payload: ClientCreate):
    conn = get_conn()
    existing = conn.execute("SELECT 1 FROM clients WHERE client_id = ?", (payload.client_id,)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(status_code=400, detail="client_id already exists")
    conn.execute(
        "INSERT INTO clients (client_id, password_hash, created_at) VALUES (?, ?, datetime('now'))",
        (payload.client_id, hash_password(payload.password)),
    )
    conn.commit()
    conn.close()
    return {"client_id": payload.client_id}


@app.get("/admin/clients", response_model=list[ClientOut], dependencies=[Depends(require_admin)])
def list_clients():
    conn = get_conn()
    rows = conn.execute("SELECT client_id, created_at FROM clients ORDER BY created_at DESC").fetchall()
    conn.close()
    return [ClientOut(**dict(row)) for row in rows]


@app.delete("/admin/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
def delete_client(client_id: str):
    conn = get_conn()
    existing = conn.execute("SELECT 1 FROM clients WHERE client_id = ?", (client_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="client_id not found")
    conn.execute("DELETE FROM clients WHERE client_id = ?", (client_id,))
    conn.commit()
    conn.close()
    try:
        storage.delete_client(client_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid client_id")


@app.post("/auth/login", response_model=TokenOut)
@limiter.limit("5/minute")
def login(request: Request, payload: LoginRequest):
    conn = get_conn()
    row = conn.execute(
        "SELECT password_hash FROM clients WHERE client_id = ?", (payload.client_id,)
    ).fetchone()
    conn.close()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid client_id or password")
    return TokenOut(access_token=create_token(payload.client_id))


@app.post("/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    client_id: Annotated[str, Depends(get_current_client)],
):
    conn = get_conn()
    row = conn.execute("SELECT password_hash FROM clients WHERE client_id = ?", (client_id,)).fetchone()
    if not row or not verify_password(payload.old_password, row["password_hash"]):
        conn.close()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Old password is incorrect")
    conn.execute(
        "UPDATE clients SET password_hash = ? WHERE client_id = ?",
        (hash_password(payload.new_password), client_id),
    )
    conn.commit()
    conn.close()
    return {"status": "ok"}


@app.post("/backup", response_model=BackupInfo)
async def upload_backup(
    client_id: Annotated[str, Depends(get_current_client)],
    file: UploadFile = File(...),
):
    content = await file.read()
    if not storage.is_sqlite_file(content):
        raise HTTPException(status_code=400, detail="File is not a valid SQLite database")
    info = storage.save_backup(client_id, content)
    return BackupInfo(**info)


@app.get("/backups", response_model=list[BackupInfo])
def get_backups(client_id: Annotated[str, Depends(get_current_client)]):
    return storage.list_backups(client_id)


@app.get("/backup/{filename}")
def download_backup(filename: str, client_id: Annotated[str, Depends(get_current_client)]):
    try:
        path = storage.resolve_backup_path(client_id, filename)
    except (ValueError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="Backup not found")
    return FileResponse(path, filename=filename, media_type="application/octet-stream")
