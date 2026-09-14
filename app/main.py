from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.internal import verify_internal_service_key
from app.config.settings import settings

app = FastAPI(title="DevBoard Analytics")

origins = [settings.DEVBOARD_ISSUE_TRACKER_URL]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", dependencies=[Depends(verify_internal_service_key)])
def read_root():
    return {"message": "DevBoard Analytics Microservice Running"}
