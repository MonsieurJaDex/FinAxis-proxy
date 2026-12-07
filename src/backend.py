import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "Backend!"}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
