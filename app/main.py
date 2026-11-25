from fastapi import FastAPI

app = FastAPI(title="bg-agent")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
