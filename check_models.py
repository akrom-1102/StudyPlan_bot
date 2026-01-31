import os
from google import genai
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if api_key:
    try:
        client = genai.Client(api_key=api_key)
        print("Listing available models...")
        # The new SDK might specific syntax for listing models,
        # but often it's client.models.list() or similar.
        # Based on typical google-genai usage:
        for m in client.models.list():
            print(f"Model: {m.name}")
            # print(f"  Methods: {m.supported_generation_methods}")
    except Exception as e:
        print(f"Error listing models: {e}")
else:
    print("No API Key found")
