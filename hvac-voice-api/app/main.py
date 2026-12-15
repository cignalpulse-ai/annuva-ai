import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.db import init_db
from app.routes import calls, config, voice
from app.services.email_bridge import run_gmail_reply_poller

load_dotenv()

UPLOAD_DIR = Path("/app/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(init_db)

    poller_task = None
    if os.getenv("ENABLE_GMAIL_IMAP_POLLER", "true").lower() == "true":
        poller_task = asyncio.create_task(run_gmail_reply_poller())
    try:
        yield
    finally:
        if poller_task:
            poller_task.cancel()


app = FastAPI(
    title="Annuva Homes Voice & Chat Receptionist API",
    version="0.2.0",
    lifespan=lifespan,
)

raw_origins = os.getenv(
    "CORS_ORIGINS",
    "https://annuva-rep.vercel.app,http://localhost:3000,http://localhost:5173",
)
origins = [
    origin.strip().rstrip("/")
    for origin in raw_origins.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "annuva-homes-api"}


app.include_router(calls.router)
app.include_router(config.router)
app.include_router(voice.router)