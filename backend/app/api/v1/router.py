from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    auth,
    bookings,
    clients,
    employees,
    expenses,
    galleries,
    loyalty,
    notifications,
    orders,
    organization,
    payments,
    retouch,
    reviews,
    services,
    studios,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(organization.router)
api_router.include_router(clients.router)
api_router.include_router(employees.router)
api_router.include_router(services.router)
api_router.include_router(studios.router)
api_router.include_router(bookings.router)
api_router.include_router(orders.router)
api_router.include_router(payments.router)
api_router.include_router(expenses.router)
api_router.include_router(galleries.router)
api_router.include_router(retouch.router)
api_router.include_router(reviews.router)
api_router.include_router(loyalty.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
