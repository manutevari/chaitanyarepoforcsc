import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GOOGLE_GEMINI_API_KEY = os.getenv("GOOGLE_GEMINI_API_KEY")

LANGCHAIN_TRACING_V2 = os.getenv("LANGCHAIN_TRACING_V2", "false")
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY")
LANGCHAIN_PROJECT = os.getenv("LANGCHAIN_PROJECT", "grievance-redressal-chatbot")


def validate_keys():
    if not OPENAI_API_KEY:
        print("Missing OpenAI API key. Set OPENAI_API_KEY in your environment.")
    if not GOOGLE_GEMINI_API_KEY:
        print("Missing Google Gemini API key. Set GOOGLE_GEMINI_API_KEY in your environment.")
    if not LANGCHAIN_API_KEY:
        print("LangSmith tracing disabled. Set LANGCHAIN_API_KEY to enable it.")
