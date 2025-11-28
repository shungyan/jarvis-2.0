# main.py
import asyncio
from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from RealtimeSTT import AudioToTextRecorder
from RealtimeTTS import TextToAudioStream, SystemEngine, AzureEngine, ElevenlabsEngine
import uvicorn
import httpx
import requests

app = FastAPI()

# Serve frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def get():
    with open("static/index.html") as f:
        return HTMLResponse(f.read())

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    recorder = AudioToTextRecorder()

    try:
        while True:
            data = await websocket.receive_text()
            if data == "start":
                recorder.start()
            elif data == "stop":
                recorder.stop()
                transcription = recorder.text()
                # send transcription
                await websocket.send_text(f"user: {transcription}")

                payload = {
                    "model": "qwen3:8b",
                    "messages": [
                        {
                            "role": "user",
                            "content": transcription,
                        }
                    ],
                    "stream": False,
                }

                # Send POST request to Ollama HTTP API
                response = requests.post("http://localhost:11434/api/chat", json=payload)

                result = response.json()["message"]["content"]

                await websocket.send_text(f"bot: {result}")

                engine = SystemEngine() # replace with your TTS engine
                stream = TextToAudioStream(engine)
                stream.feed(result)
                stream.play_async()
            else:
                continue
    except Exception as e:
        print("WebSocket closed", e)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=1234, reload=True)