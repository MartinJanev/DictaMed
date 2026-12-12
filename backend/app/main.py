# SHARED: wires the three routers + serves the built React app.
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import samples
from app.routers import document, report, transcribe, verify

DIST = samples.ROOT / "frontend" / "dist"

app = FastAPI(title="DictaMed Guard")
app.include_router(transcribe.router)
app.include_router(report.router)
app.include_router(verify.router)
app.include_router(document.router)
app.include_router(samples.router)


# Must stay last: catches every path not matched above.
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
