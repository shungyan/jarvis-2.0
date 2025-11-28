uv pip install fastapi uvicorn

# for stt
uv pip install soundfile openwakeword faster_whisper pvporcupine webrtcvad
uv pip install torch==2.5.1+cu121 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121

# for tts
uv pip install -U realtimetts[all]