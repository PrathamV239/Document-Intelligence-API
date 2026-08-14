from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import upload, ask


app = FastAPI(title="Document Intelligence API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite's default dev port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(ask.router)


@app.get("/")
def health_check():
    return {"status": "ok"}