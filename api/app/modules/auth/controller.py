from typing import Annotated, List
from fastapi import HTTPException, APIRouter, Depends, Request,Body, Security, Query, Path, Response
from fastapi.security import OAuth2PasswordRequestForm
from datetime import date
from app.core.dependencies import get_current_active_user, get_current_admin_user, get_auth_services
from app.modules.auth.services import AuthService
from app.modules.auth.models import User
from app.modules.auth.schemas import Register, ReadRefreshToken, AdminReadRefreshToken
from app.core.rate_limiter import limiter
from app.core.config import settings
from app.core.exceptions import ServiceError

router = APIRouter(prefix="/auth", tags=["Auth"])


@limiter.limit(settings.RATE_LIMIT)
@router.get("/me/sessions", status_code=200, response_model=List[ReadRefreshToken])
async def get_my_sessions(
        services: Annotated[AuthService, Depends(get_auth_services)],
        user: Annotated[User, Depends(get_current_active_user)],
        request: Request):
    try:
        return await services.read_my_refresh_tokens(user.id)
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)


@router.post("/me/logout/{session_id}", status_code=204)
@limiter.limit(settings.RATE_LIMIT)
async def logout_my_session(
        service: Annotated[AuthService, Depends(get_auth_services)],
        current_user: Annotated[User, Depends(get_current_active_user)],
        request: Request,
        session_id: Annotated[int, Path(..., gt=0)]
):
    try:
        await service.revoke_refresh_token_by_id(session_id, current_user)
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code,
                            detail=e.detail,
                            headers = {"WWW-Authenticate": "Bearer"},
                            )

@limiter.limit(settings.RATE_LIMIT)
@router.get("/sessions", status_code=200, response_model=List[AdminReadRefreshToken])
async def get_sessions(
        services: Annotated[AuthService, Depends(get_auth_services)],
        user: Annotated[User, Depends(get_current_admin_user)],
        request: Request,
        user_id: Annotated[int | None, Query(ge=1)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 10,
        offset: Annotated[int, Query(ge=0)] = 0,
        revoked: Annotated[bool | None, Query()] = None,
        date_from: Annotated[date | None, Query(description="formate: YYYY-MM-DD", examples=["2026-06-14"])] = None,
        date_to: Annotated[date | None, Query(description="formate: YYYY-MM-DD", examples=["2026-06-14"])] = None,
):
    try:
        return await services.read_refresh_tokens(user, user_id, limit, offset, revoked, date_from, date_to)
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

@limiter.limit(settings.RATE_LIMIT)
@router.post("/register", status_code=201)
async def register(
    services: Annotated[AuthService, Depends(get_auth_services)],
    data: Register,
    request: Request,
    response: Response,
):
    try:
        access_token, refresh_token, cookie_fingerprint = await services.register(data, request)
        response.set_cookie(
            key="secure_fgp",
            value=cookie_fingerprint,
            httponly=True,
            secure= not settings.DEBUG,
            samesite="strict",
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        )
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

@limiter.limit(settings.RATE_LIMIT)
@router.post("/login", status_code=200)
async def login(services: Annotated[AuthService, Depends(get_auth_services)], form_data:Annotated[OAuth2PasswordRequestForm, Depends()],
                request: Request,
                response:Response):
    try:
        access_token, refresh_token, cookie_fingerprint = await services.login(form_data.username, form_data.password, request)
        response.set_cookie(
            key="secure_fgp",
            value=cookie_fingerprint,
            httponly=True,  # Bloquea lectura de JavaScript (Inmune a XSS) [auth0.com]
            secure=not settings.DEBUG,  # Solo viaja por HTTPS [auth0.com]
            samesite="strict",  # Protege contra CSRF [auth0.com]
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
        )

        return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

@limiter.limit(settings.REFRESH_RATE_LIMIT)
@router.post("/refresh", status_code=200)
async def refresh(
        service:Annotated[AuthService, Depends(get_auth_services)],
        refresh_token:Annotated[str, Body(embed=True)],
        response: Response,
        request: Request):
    try:
        access_token, refresh_token, cookie_fingerprint = await service.refresh_token_pair(refresh_token, request)
        response.set_cookie(
            key="secure_fgp",
            value=cookie_fingerprint,
            httponly=True,  # Bloquea lectura de JavaScript (Inmune a XSS) [auth0.com]
            secure=True,  # Solo viaja por HTTPS [auth0.com]
            samesite="strict",  # Protege contra CSRF [auth0.com]
            max_age=604800  # Tiempo de vida idéntico al refresh token
        )
        return {"access_token":access_token, "refresh_token": refresh_token, "token_type":"bearer"}
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code,
                            detail=e.detail,
                            headers={"WWW-Authenticate": "Bearer"},
                            )


@router.post("/logout/{session_id}", status_code=204)
@limiter.limit(settings.RATE_LIMIT)
async def logout_session(
        service:Annotated[AuthService, Depends(get_auth_services)],
        current_user:Annotated[User, Depends(get_current_admin_user)], request: Request,
        session_id:Annotated[int, Path(..., gt=0)]):
    try:
        await service.revoke_refresh_token_by_id(session_id, current_user)
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code,
                            detail=e.detail,
                            headers = {"WWW-Authenticate": "Bearer"},
                            )

@router.post("/logout", status_code=204)
@limiter.limit(settings.RATE_LIMIT)
async def logout(service:Annotated[AuthService, Depends(get_auth_services)],
                 refresh_token:Annotated[str, Body(embed=True)],
                 current_user:Annotated[User, Depends(get_current_active_user)],
                 request: Request):
    try:
        await service.revoke_refresh_token(refresh_token, current_user.id, request)
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code,
                            detail=e.detail,
                            headers = {"WWW-Authenticate": "Bearer"},
                            )

@router.post("/logout-all", status_code=204)
@limiter.limit(settings.RATE_LIMIT)
async def logout_all(service:Annotated[AuthService, Depends(get_auth_services)],
                    current_user:Annotated[User, Depends(get_current_active_user)],
                    request:Request):
    try:
        await service.revoke_all_refresh_token(current_user)
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail, headers={"WWW-Authenticate": "Bearer"})



@router.post("/clean-up-refresh-tokens", status_code=204, dependencies=[Security(get_current_admin_user,scopes=["users:manager"])])
async def clean_up_refresh_tokens(service:Annotated[AuthService, Depends(get_auth_services)]):
    try:
        await service.clean_up_expired_tokens()
    except ServiceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)






