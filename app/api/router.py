"""Versioned API router."""
from fastapi import APIRouter

from app.api.routes.accounting import router as accounting_router
from app.api.routes.ai import router as ai_router
from app.api.routes.ai_tasks import router as ai_tasks_router
from app.api.routes.ai_memory import router as ai_memory_router
from app.api.routes.ai_skills import router as ai_skills_router
from app.api.routes.ai_tools import router as ai_tools_router
from app.api.routes.audit import router as audit_router
from app.api.routes.construction import router as construction_router
from app.api.routes.education import router as education_router
from app.api.routes.engagement import router as engagement_router
from app.api.routes.health import router as health_router
from app.api.routes.files import router as files_router
from app.api.routes.identity import router as identity_router
from app.api.routes.listings import router as listings_router
from app.api.routes.memberships import router as memberships_router
from app.api.routes.organizations import router as organizations_router
from app.api.routes.platform_operations import router as platform_operations_router
from app.api.routes.property import router as property_router
from app.api.routes.procurement import router as procurement_router
from app.api.routes.reconciliation import router as reconciliation_router
from app.api.routes.orders import router as orders_router
from app.api.routes.seller import router as seller_router
from app.api.routes.role_entitlements import router as role_entitlements_router
from app.api.routes.suppliers import router as suppliers_router
from app.api.routes.transport import router as transport_router
from app.api.routes.workforce import router as workforce_router
from app.api.routes.workforce_requests import router as workforce_requests_router
from app.api.routes.workforce_messages import router as workforce_messages_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(files_router)
api_router.include_router(identity_router)
api_router.include_router(organizations_router)
api_router.include_router(memberships_router)
api_router.include_router(listings_router)
api_router.include_router(orders_router)
api_router.include_router(audit_router)
api_router.include_router(accounting_router)
api_router.include_router(construction_router)
api_router.include_router(education_router)
api_router.include_router(engagement_router)
api_router.include_router(reconciliation_router)
api_router.include_router(seller_router)
api_router.include_router(role_entitlements_router)
api_router.include_router(suppliers_router)
api_router.include_router(transport_router)
api_router.include_router(workforce_router)
api_router.include_router(workforce_requests_router)
api_router.include_router(workforce_messages_router)
api_router.include_router(property_router)
api_router.include_router(platform_operations_router)
api_router.include_router(procurement_router)
api_router.include_router(ai_router)
api_router.include_router(ai_tasks_router)
api_router.include_router(ai_memory_router)
api_router.include_router(ai_skills_router)
api_router.include_router(ai_tools_router)
