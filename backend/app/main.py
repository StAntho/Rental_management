from fastapi import FastAPI
from backend.app.core.config import settings

app = FastAPI(
    title=settings.APP_NAME,
    description="API de gestion de patrimoine immobilier et locatif",
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)


@app.get("/")
def root():
    return {
        "message": "Bienvenue sur l'API de gestion locative",
        "status": "online",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}