from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routers import auth, bov, comps, documents, imports, properties

app = FastAPI(
    title="CRE BOV Intelligence Platform",
    description=(
        "Commercial real estate intelligence and Broker Opinion of Value API: "
        "properties, comparable transactions, availability, valuations, and "
        "BOV report generation."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(properties.router)
app.include_router(imports.router)
app.include_router(comps.router)
app.include_router(bov.router)
app.include_router(documents.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
