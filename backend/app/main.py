from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings

app = FastAPI(
    title="DesignDojo API",
    description="Backend service for DesignDojo - The AI System Design Interview Panel",
    version="0.1.0",
)

# CORS configuration allowing frontend origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {
        "service": "DesignDojo API",
        "status": "online",
        "version": "0.1.0",
        "stage": "Week 1 - Day 1 Skeleton",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}
