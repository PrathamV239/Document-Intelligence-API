import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))
load_dotenv(os.path.join(BACKEND_DIR, ".env"))

from app.routers import upload, ask, documents
from app.auth import AuthenticatedUser

app = FastAPI(title="Document Intelligence API")

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_CORS_ORIGINS",
        "http://localhost:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(ask.router)
app.include_router(documents.router)


@app.get("/")
def health_check():
    return {"status": "ok"}


@app.get("/me")
def current_user(user: AuthenticatedUser):
    return {
        "email": user.get("email"),
        "name": user.get("name"),
        "subject": user.get("sub"),
    }