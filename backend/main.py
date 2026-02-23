"""
main.py — FastAPI backend for CodeReviewer
"""
import os
import json
import pathlib
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from reviewer import review_code, chat_about_code

BASE_DIR = pathlib.Path(__file__).parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

@app.get("/")
async def root():
    return FileResponse(str(FRONTEND_DIR / "index.html"))

@app.post("/review")
async def review(
    code: str = Form(None),
    file: UploadFile = File(None),
):
    if file:
        content = await file.read()
        try:
            code_text = content.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="File must be a text/code file")
        filename = file.filename
    elif code:
        code_text = code
        filename = None
    else:
        raise HTTPException(status_code=400, detail="Provide either code or a file")

    if len(code_text.strip()) < 10:
        raise HTTPException(status_code=400, detail="Code is too short to review")
    if len(code_text) > 50000:
        raise HTTPException(status_code=400, detail="Code too long (max 50,000 chars)")

    result = await review_code(code_text, filename)
    result["original_code"] = code_text
    return result

class ChatRequest(BaseModel):
    code: str
    review: dict
    history: list[dict] = []
    question: str

@app.post("/chat")
async def chat(req: ChatRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Empty question")

    async def generate():
        import asyncio
        try:
            answer = await chat_about_code(req.code, req.review, req.history, req.question)
            words = answer.split(" ")
            for i, word in enumerate(words):
                text = word + (" " if i < len(words) - 1 else "")
                yield f"data: {json.dumps({'type': 'token', 'text': text})}\n\n"
                await asyncio.sleep(0.01)
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)