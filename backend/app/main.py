from fastapi import FastAPI

from app.routers.monitoring import router

app = FastAPI(
    title="AquaGuard API",
    description="가상 양식장 모니터링 및 규칙 기반 상담을 위한 데모 API입니다.",
    version="0.2.0",
)
app.include_router(router)
