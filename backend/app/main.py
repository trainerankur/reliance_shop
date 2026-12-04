from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.requests import Request

from app.auth import (
    AuthenticationConfigurationError,
    create_access_token,
    get_auth_settings,
    verify_access_token,
    verify_login,
)
from app.database import DatabaseConfigurationError, ProductStorageError
from app.models import LoginRequest, LoginResponse, Product, StockQuantityUpdate
from app.services.product_service import (
    get_product,
    list_low_stock_products,
    list_products,
    update_product_stock,
)

app = FastAPI(title="Reliance Digital Store Operations API", version="1.0.0")
_bearer_auth = HTTPBearer(auto_error=False)


@app.exception_handler(AuthenticationConfigurationError)
async def authentication_configuration_error_handler(
    request: Request, error: AuthenticationConfigurationError
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Authentication is not configured correctly."},
    )


@app.exception_handler(ProductStorageError)
async def product_storage_error_handler(
    request: Request, error: ProductStorageError
) -> JSONResponse:
    if isinstance(error, DatabaseConfigurationError):
        detail = "Product database is not configured."
    else:
        detail = "Product data is temporarily unavailable."
    return JSONResponse(status_code=503, content={"detail": detail})


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/auth/login", response_model=LoginResponse)
def login(credentials: LoginRequest):
    settings = get_auth_settings()
    if not verify_login(credentials.username, credentials.password, settings):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {
        "access_token": create_access_token(settings),
        "token_type": "bearer",
        "expires_in": 1800,
    }


def require_authenticated_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_auth)
    ],
) -> str:
    settings = get_auth_settings()
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not verify_access_token(credentials.credentials, settings)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return settings.username


@app.get(
    "/api/products",
    response_model=list[Product],
    dependencies=[Depends(require_authenticated_user)],
)
def get_products(
    search: str | None = None,
):
    return list_products(search)


@app.get(
    "/api/products/low-stock",
    response_model=list[Product],
    dependencies=[Depends(require_authenticated_user)],
)
def get_low_stock_products(threshold: int = Query(default=5, ge=0)):
    return list_low_stock_products(threshold)


@app.get(
    "/api/products/{product_id}",
    response_model=Product,
    dependencies=[Depends(require_authenticated_user)],
)
def get_product_by_id(product_id: int):
    product = get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@app.patch(
    "/api/products/{product_id}/stock",
    response_model=Product,
    dependencies=[Depends(require_authenticated_user)],
)
def patch_product_stock(product_id: int, update: StockQuantityUpdate):
    product = update_product_stock(product_id, update.stock_quantity)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
