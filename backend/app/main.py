"""FastAPI application entrypoint for IncidentBrain."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import demo, incidents, memory, webhooks

app = FastAPI(
    title="IncidentBrain API",
    version="0.1.0",
    description="Autonomous SRE War Room powered by Hindsight 4-Network Memory & Groq",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(incidents.router)
app.include_router(memory.router)
app.include_router(demo.router)
app.include_router(webhooks.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
