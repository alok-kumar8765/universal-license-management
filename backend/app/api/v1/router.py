from fastapi import APIRouter

from app.api.v1.endpoints import auth, products_and_licenses

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(products_and_licenses.router)