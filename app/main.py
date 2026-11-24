from fastapi import FastAPI

app = FastAPI(title="PayOps API")


@app.get("/")
def home():
    return {"message": "Welcome to PayOps API"}


@app.get("/health")
def health():
    return {"status": "ok"}
