"""Demo 模板占位文件：API 服务入口"""

from fastapi import FastAPI

app = FastAPI(title="API Service Template")


@app.get("/health")
def health() -> dict:
    return {"status": "healthy"}
