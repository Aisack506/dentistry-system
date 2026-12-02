from contextlib import asynccontextmanager
import app.model_registry  # noqa: F401
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from app.core.rate_limiter import limiter
from slowapi.extension import RateLimitExceeded, _rate_limit_exceeded_handler
from app.core.logging_config import setup_logging
from prometheus_fastapi_instrumentator import Instrumentator
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
import secrets

from app.core.redis_client import close_redis, get_redis_client

from app.modules.auth.controller import router as auth_router
from app.modules.patients.controllers import router as patient_router
from app.modules.catalog.controllers import router as catalog_router
from app.modules.doctors.controllers import router as doctor_router
# from app.modules.users_clinic.controllers import router as users_clinic_router
# from app.modules.appointments.controllers import router as appointments_router
# from app.modules.clinical.controllers import router as clinical_router
# from app.modules.treatment_plans.controllers import router as treatment_plans_router
# from app.modules.billing.controllers import router as billing_router


setup_logging()
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await get_redis_client().ping()
    yield
    # Shutdown
    await close_redis()

app = FastAPI(title="Dentistry Project", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Protección para /metrics
security = HTTPBasic()

def validate_credentials_prometheus(credentials: HTTPBasicCredentials = Depends(security)):
    is_valid_username = secrets.compare_digest(credentials.username, settings.PROMETHEUS_USER)
    is_valid_pass = secrets.compare_digest(credentials.password, settings.PROMETHEUS_PASS)

    if not (is_valid_username and is_valid_pass):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No authorized",
            headers={"WWW-Authenticate": "Basic"},
        )

# Configuramos endppint /metrics (prometheus lo hace automaticamente)
#   Metrics nos muestra la velocidad y v    olumen de cada endpoint cuántas veces se consultan y cuánto tardan en milisegundos),
#       el estado de tus recursos internos (pools database)
#       y las métricas del contenedor o máquina (el consumo de RAM y CPU).
instrumentator = Instrumentator(
    should_group_status_codes=False, # Para que guarde el número exacto del código http
    excluded_handlers=[ # Ignora endpoints indicados para que no sean agregado en las métricas
        "/health",
        "/ready",
        "/metrics",
        "/docs",
        "/openapi.json",
    ]
)
# Encender el sistemas de metrics, crea automaticamente la ruta /metrics
instrumentator.instrument(app).expose(app, endpoint="/metrics", dependencies=[Depends(validate_credentials_prometheus)])


@app.get("/")
async def root():
    return {"message": "Welcome to Dentistry Project"}


app.include_router(auth_router)
app.include_router(patient_router)
app.include_router(catalog_router)
app.include_router(doctor_router)
# app.include_router(users_clinic_router)
# app.include_router(appointments_router)
# app.include_router(clinical_router)
# app.include_router(treatment_plans_router)
# app.include_router(billing_router)