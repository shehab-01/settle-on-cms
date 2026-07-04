from fastapi import FastAPI
from pydantic import BaseModel
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware

from database import engine, Base
from api.routers import test_router


class HealthCheck(BaseModel):
    status: str = "ok"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create all tables on startup (safe to run repeatedly)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Database connected")
    yield
    await engine.dispose()
    print("Database disconnected")


app = FastAPI(
    title="settle-on-cms",
    description="A complete example with Pydantic, Router, and CORS",
    version="1.0.0",
    lifespan=lifespan,
)

origins = [
    "http://localhost",
    "http://localhost:2020",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

app.include_router(test_router.router, tags=["Test Router"])


@app.get("/", tags=["Root"])
async def read_root():
    """Root endpoint to confirm the API is running."""
    return {"message": "Welcome to the API!"}


@app.get("/health", response_model=HealthCheck, tags=["Health"])
async def health_check():
    """Returns ok if the app is healthy."""
    return HealthCheck(status="ok")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=3030, reload=True)
