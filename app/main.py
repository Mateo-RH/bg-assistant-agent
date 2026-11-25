from fastapi import FastAPI
from mangum import Mangum

app = FastAPI(title="bg-agent")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# AWS Lambda entrypoint (API Gateway HTTP API -> ASGI)
handler = Mangum(app, lifespan="off")
