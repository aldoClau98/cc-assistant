"""
Changelog
- 2026-06-08: revisione iniziale del bootstrap FastAPI
- 2026-06-08: aggiunta configurazione CORS minima e route root
- 2026-06-08: inclusione router health e query
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .routes import health, query

app = FastAPI(
    title="CC-Assistant API",
    description="Assistente valutatore Common Criteria MVP",
    version="0.1.0",
)

# Configurazione CORS temporanea per sviluppo locale.
# In produzione va ristretta a origini esplicite.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="app/web/static"), name="static")
templates = Jinja2Templates(directory="app/web/templates")

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(query.router, prefix="/api", tags=["query"])

"""
@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):

    Restituisce la pagina HTML principale dell'applicazione.

    Questa route serve l'interfaccia web minima del progetto.

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
        },
    )
"""
@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    """
    Restituisce la pagina HTML principale dell'applicazione.

    Questa route serve l'interfaccia web minima del progetto.
    """
    return templates.TemplateResponse(
        request,
        "index.html",
        {},
    )

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.api.main:app", host="127.0.0.1", port=8000, reload=True)
