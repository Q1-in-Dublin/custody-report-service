from fastapi import FastAPI

from doc_pipeline_api.routers import holdings

app = FastAPI(title="doc-pipeline-api")
app.include_router(holdings.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
