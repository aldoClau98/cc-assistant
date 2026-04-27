from fastapi import FastAPI

app = FastAPI(title="CC Assistant")

@app.get("/")
def read_root():
    return {"status": "ok", "message": "CC Assistant backend attivo"}
