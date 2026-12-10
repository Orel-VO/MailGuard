import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from contracts import BatchRequest, Prediction, PredictRequest
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import APIKeyHeader
from model import SpamDetector


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.detector = SpamDetector()
    app.state.key = os.getenv("SPAM_API_KEY")
    yield


app = FastAPI(title="Message Shield", version="3", lifespan=lifespan)
key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def authorize(request: Request, key: str | None = Security(key_header)):
    expected = request.app.state.key
    if expected and not secrets.compare_digest((key or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    errors = [{k: error[k] for k in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health")
async def health():
    return {"status": "ok", "model": "v3", "threshold": app.state.detector.threshold}


@app.get("/gmail.user.js", response_class=FileResponse)
async def gmail_script():
    return FileResponse(
        Path(__file__).with_name("gmail.user.js"),
        media_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@app.post("/v1/predict", dependencies=[Depends(authorize)])
def predict(body: PredictRequest) -> Prediction:
    return app.state.detector.predict([body.message])[0]


@app.post("/v1/predict/batch", dependencies=[Depends(authorize)])
def predict_batch(body: BatchRequest) -> list[Prediction]:
    return app.state.detector.predict(body.messages)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001, access_log=False)
