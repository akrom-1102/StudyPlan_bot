from plan_generator import generate_study_plan
import os
from dotenv import load_dotenv

load_dotenv()
print(f"DEBUG: API Key present: {'Yes' if os.getenv('GEMINI_API_KEY') else 'No'}")
print(f"DEBUG: API Key value (first 5 chars): {os.getenv('GEMINI_API_KEY')[:5] if os.getenv('GEMINI_API_KEY') else 'None'}")

print("Attempting to generate plan...")
plan = generate_study_plan("6.5", "7.5", "Writing", "2 weeks", 7)
print("\nGenerated Plan Start:")
print(plan[:100])
print("...End of Plan Snippet")
