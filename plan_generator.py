import os
import logging
import re
import time
import json
from google import genai
from google.genai import types
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

def _get_best_model(client):
    """
    Helper to list models and select the best available one.
    Prioritizes Flash, then Pro.
    Returns the FULL model name (e.g. 'models/gemini-1.5-flash').
    """
    try:
        logger.info("Listing available models to find best match...")
        models = list(client.models.list())
        # m.name usually contains "models/gemini-..."
        model_names = [m.name for m in models]
        logger.info(f"Available models: {model_names}")

        # Priority list
        priorities = [
            "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash", 
            "gemini-1.5-pro", "gemini-1.0-pro"
        ]
        
        for p in priorities:
            # Check for exact match or suffix match
            for m in model_names:
                if m.endswith(p):
                    logger.info(f"Selected model: {m}")
                    return m
        
        # Fallback if no specific match found, but list wasn't empty
        if model_names:
            fallback = model_names[0]
            logger.warning(f"No preferred model found. Using first available: {fallback}")
            return fallback

    except Exception as e:
        logger.warning(f"Failed to list models: {e}")
    
    # Ultimate fallback
    return "models/gemini-1.5-flash"

def generate_study_plan(level, target_score, weakness, time_left, duration):
    """
    Generates a study plan using Google Gemini (v1 API).
    Enforces JSON output to guarantee short, structured plans for Telegram.
    """
    
    # 1. Robustly parse 'duration' (num days)
    try:
        if isinstance(duration, int):
            days = duration
        else:
            match = re.search(r"(\d+)", str(duration))
            days = int(match.group(1)) if match else 7
    except Exception:
        days = 7

    api_key = os.getenv("GEMINI_API_KEY")
    
    # 2. Try using AI if key is present
    if api_key and api_key != "your_gemini_api_key_here":
        try:
            # Force v1 API version
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(api_version="v1")
            )
            
            # Select model
            model_name = _get_best_model(client)
            logger.info(f"Using API Version: v1 | Model: {model_name}")

            prompt = (
                f"Create a strict {days}-day IELTS study plan. "
                f"Current Band: {level}, Target Band: {target_score}, Weakness: {weakness}. "
                f"Exam in {time_left}. "
                "The plan must focus on bridging the gap between current and target scores. "
                "You must return VALID JSON only. No strings, no markdown.\n"
                "The JSON must be a list of objects. Each object represents one day.\n"
                "Schema: [{'day': 1, 'focus': 'IELTS Topic', 'tasks': ['Task 1', 'Task 2', 'Task 3']}]\n"
                "Rules:\n"
                "1. Exactly 3 short IELTS-specific tasks per day.\n"
                "2. Max 8-10 words per task. Use clear English.\n"
                "3. Focus topic must be IELTS-related (e.g., 'Writing Task 2', 'Listening Sec 1').\n"
                "4. Example JSON Structure:\n"
                "[{\"day\": 1, \"focus\": \"Writing Task 2\", \"tasks\": [\"Study agree/disagree layout\", \"Write one intro paragraph\", \"Check 5 academic verbs\"]}]\n"
                "5. Do NOT output markdown formatting (like ```json), just the raw JSON."
            )
            
            logger.info(f"Generating plan for {days} days. Please wait...")
            
            retries = 2
            for attempt in range(retries):
                try:
                    # Request JSON response type if supported
                    response = client.models.generate_content(
                        model=model_name, 
                        contents=prompt
                    )
                    if response.text:
                        # Parse JSON
                        try:
                            clean_text = response.text.strip()
                            # Handle potential markdown wrappers if the model ignores instruction
                            if clean_text.startswith("```"):
                                lines = clean_text.splitlines()
                                if lines[0].startswith("```"):
                                    lines = lines[1:]
                                if lines and lines[-1].startswith("```"):
                                    lines = lines[:-1]
                                clean_text = "\n".join(lines).strip()
                                
                            plan_data = json.loads(clean_text)
                            
                            def escape_markdown(text):
                                """Escapes MarkdownV2 special characters except for those used in our structure."""
                                # We escape everything except '*' (for bold) and we handle '>' manually
                                characters = r"\_[]()~`>#+-=|{}.!"
                                return re.sub(f"([{re.escape(characters)}])", r"\\\1", str(text))

                            # Format for Telegram with strict Python-side truncation
                            output_lines = []
                            for day in plan_data:
                                d_num = day.get('day', '?')
                                
                                # Force truncation to guarantee brevity
                                focus = str(day.get('focus', 'General Practice'))[:35] # Max 35 chars
                                
                                # Use '>' for blockquotes. Do not escape the leading '>'
                                output_lines.append(f"> *Day {d_num}:*")
                                output_lines.append(f"> Focus: {escape_markdown(focus)}")
                                output_lines.append("> Tasks:")
                                
                                tasks = day.get('tasks', [])
                                for t in tasks:
                                    # Hard limit: 10 words or 60 chars maximum
                                    clean_task = str(t).replace("**", "").replace("*", "").strip()
                                    words = clean_task.split()
                                    if len(words) > 10:
                                        clean_task = " ".join(words[:10]) + "..."
                                    if len(clean_task) > 60:
                                        clean_task = clean_task[:57] + "..."
                                        
                                    output_lines.append(f"> \\- {escape_markdown(clean_task)}")
                                output_lines.append("") # Empty line between days
                            
                            return "\n".join(output_lines).strip()

                        except json.JSONDecodeError:
                            logger.error("Failed to parse JSON response")
                            # If last attempt, raise to trigger fallback
                            if attempt == retries - 1:
                                raise ValueError("Invalid JSON received")

                except Exception as e:
                    error_str = str(e)
                    logger.warning(f"Attempt {attempt+1} failed: {error_str}")
                    
                    if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                         if attempt < retries - 1:
                             time.sleep(5)
                             continue
                    # On other errors (or last retry), we fall through
                    
        except Exception as e:
            logger.exception("Gemini API call failed or parsing error. Using fallback template.")
    else:
        logger.warning("GEMINI_API_KEY missing or invalid. Using fallback.")

    # 3. Fallback Template Logic
    logger.info("Generating fallback template plan.")
    
    def escape_markdown(text):
        characters = r"\_[]()~`>#+-=|{}.!"
        return re.sub(f"([{re.escape(characters)}])", r"\\\1", str(text))

    plan = []
    
    for i in range(1, days + 1):
        plan.append(f"> *Day {i}:*")
        plan.append(f"> Focus: General Review")
        plan.append("> Tasks:")
        
        if "writing" in str(weakness).lower():
            plan.append("> \\- Review Task 2 structures")
            plan.append("> \\- Write 1 body paragraph")
            plan.append("> \\- Practice academic linking words")
        elif "reading" in str(weakness).lower():
            plan.append("> \\- Practice Skimming technique")
            plan.append("> \\- Do 1 True/False/Not Given set")
            plan.append("> \\- List 10 new synonym pairs")
        elif "listening" in str(weakness).lower():
            plan.append("> \\- Do Section 1 practice test")
            plan.append("> \\- Practice spelling difficult names")
            plan.append("> \\- Listen for specific numbers/dates")
        elif "speaking" in str(weakness).lower():
            plan.append("> \\- Record Part 2 cue card")
            plan.append("> \\- Review Part 1 common topics")
            plan.append("> \\- Practice with a timer")
        else:
            plan.append("> \\- Practice 1 Full Reading Passage")
            plan.append("> \\- Listen to IELTS Podcast episode")
            plan.append("> \\- Review typical IELTS vocabulary")
            
        plan.append("")

    return "\n".join(plan).strip()
