from fastapi import FastAPI

app = FastAPI(title="Asistente de pedidos")


@app.get("/salud")
def salud() -> dict[str, str]:
    return {"estado": "ok"}
