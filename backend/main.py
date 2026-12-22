from fastapi import FastAPI
app = FastAPI(title="Twiggy Commerce API",version="1.0.0")
@app.get("/")
def root():
    return {"message": "Welcome to Twiggy Genie", "status":"running"}
@app.get("/health")
def health_check():
    return {"status":"healthy","service":"Twiggy Commerce API"}
