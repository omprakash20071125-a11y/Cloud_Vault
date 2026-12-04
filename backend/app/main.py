from fastapi import FastAPI

app = FastAPI(title="cloud vault API", description="A cloud file storage and sharing platform", version="1.0.0")

@app.get("/")
def home():
    return {
        "message": "Welcome to the cloud vault API!"
    }

@app.get("/health")
def health_check():
    return {"message": "API is running!"}

