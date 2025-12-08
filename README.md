# Jarvis

A personal AI assistant inspired by Iron Man’s Jarvis.  
This pipeline integrates **Speech-to-Text (STT)**, **Large Language Model (LLM)**, and **Text-to-Speech (TTS)**. You can chat with Jarvis and ask him to do tasks (currently via LLM; agent integration coming soon!).

## Features

- Convert your speech to text (STT)
- Process commands and conversations using an LLM
- Respond with natural voice using TTS
- Interactive terminal interface

## Prerequisites

- [uv](https://pypi.org/project/uv/)
- [Ollama](https://ollama.com/)  

## Setup

1. Create a virtual environment:

```bash
uv venv
```

## Install the Required Packages

```bash
uv pip install -r requirements.txt
```

## Run

Start the terminal interface:
```bash
uv run main_terminal.py
```

## Roadmap
- [ ] Integrate with an agent for autonomous tasks


 ****
