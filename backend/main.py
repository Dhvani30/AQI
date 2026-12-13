import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from db_service import test_connection
from router import api, auth, cache, environment, forecast, location, model_info, routes, spatial, user

app = FastAPI(title="AQI prediction API")
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
FRONTEND_INDEX = FRONTEND_DIST / "index.html"
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],)
app.include_router(environment.router)
app.include_router(api.router)
app.include_router(auth.router)
app.include_router(location.router)
app.include_router(user.router)
app.include_router(forecast.router)
app.include_router(spatial.router)
app.include_router(routes.router)
app.include_router(model_info.router)
app.include_router(cache.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = []
    for error in exc.errors():
        safe_error = dict(error)
        if request.url.path in {"/auth/login", "/auth/register"} or "password" in error.get("loc", ()):
            safe_error.pop("input", None)
        errors.append(safe_error)
    return JSONResponse(status_code=422, content=jsonable_encoder({"detail": errors}))

@app.get("/")
def read_root():
    if FRONTEND_INDEX.is_file():
        return FileResponse(FRONTEND_INDEX)
    return {"message": "Welcome to the AQI prediction API!"}


@app.get("/health")
def health_check():
    db_health = test_connection()
    return {"status": "healthy", "database_connected": db_health}


@app.get("/{frontend_path:path}", include_in_schema=False)
def serve_frontend(frontend_path: str):
    """Serve the built React app and let the client router handle page URLs."""
    if not FRONTEND_INDEX.is_file():
        raise HTTPException(status_code=404, detail="Not found")

    first_segment = frontend_path.split("/", maxsplit=1)[0]
    if first_segment in {"api", "auth", "health", "location", "users"}:
        raise HTTPException(status_code=404, detail="Not found")

    frontend_root = FRONTEND_DIST.resolve()
    requested_file = (frontend_root / frontend_path).resolve()
    if requested_file.is_relative_to(frontend_root) and requested_file.is_file():
        return FileResponse(requested_file)

    if Path(frontend_path).suffix:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(FRONTEND_INDEX)
