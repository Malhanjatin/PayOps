from fastapi import FastAPI

from app.api.router import api_router

app = FastAPI(title="PayOps API")
app.include_router(api_router)


@app.get("/", include_in_schema=False)
def home():
    return {"message": "Welcome to PayOps API"}
