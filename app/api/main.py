from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from .routes import query


# Router da includere (stub per ora)
from .routes import health  # Da creare dopo

app = FastAPI(
    title="CC-Assistant API",
    description="Assistente valutatore Common Criteria MVP",
    version="0.1.0"
)

# Middleware CORS sicuro per sviluppo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Solo sviluppo, restringi in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static e templates per UI
app.mount("/static", StaticFiles(directory="app/web/static"), name="static")
templates = Jinja2Templates(directory="app/web/templates")

# Include router
app.include_router(health.router, prefix="/api", tags=["health"])

# Root endpoint per UI
@app.get("/", response_class=HTMLResponse)
async def read_root():
    return templates.TemplateResponse("index.html", {"request": {}})
   
#query endpoint
app.include_router(query.router, prefix="/api", tags=["query"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
