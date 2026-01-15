from fastapi import FastAPI
import uvicorn

app = FastAPI()

async def factorial(n):
    if n == 0 or n == 1:
        return 1
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result

@app.get("/{x}")
async def read_root(x: int):
    result = await factorial(x)
    return {"result": result}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
