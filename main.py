import os
import logging
import re
import asyncio
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ConversationHandler, ContextTypes
from dotenv import load_dotenv
from plan_generator import generate_study_plan

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()
TOKEN = os.getenv("TELEGRAM_TOKEN")

# States
# States
LEVEL, TARGET_SCORE, WEAKNESS, TIME_LEFT, DURATION = range(5)

async def send_long_message(update: Update, text: str, reply_markup=None):
    """
    Sends a message that might be longer than Telegram's 4096 character limit.
    Splits the message into chunks.
    """
    max_length = 4096
    parts = [text[i:i + max_length] for i in range(0, len(text), max_length)]
    
    for i, part in enumerate(parts):
        # Only attach reply_markup to the last part
        markup = reply_markup if i == len(parts) - 1 else None
        await update.message.reply_text(part, reply_markup=markup, parse_mode='MarkdownV2')


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Starts the conversation and asks the user about their current IELTS band."""
    reply_keyboard = [["4.0 - 5.0", "5.5 - 6.0"], ["6.5", "7.0+"]]
    await update.message.reply_text(
        "Hi! I'm your IELTS Study Plan Bot.\n"
        "Let's create a personalized IELTS study plan tailored to your target score and weaknesses.\n\n"
        "First, what is your current IELTS Band level?",
        reply_markup=ReplyKeyboardMarkup(
            reply_keyboard, one_time_keyboard=True, input_field_placeholder="Select your current Band"
        ),
    )
    return LEVEL

async def level(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Stores the level and asks for the weakness."""
    user = update.message.from_user
    level = update.message.text
    context.user_data["level"] = level
    logger.info("Level of %s: %s", user.first_name, level)
    
    reply_keyboard = [["6.0", "6.5"], ["7.0", "7.5"], ["8.0", "8.5+"]]

    await update.message.reply_text(
        f"Understood. A Band {level} is a solid foundation.\n"
        "Now, what is your **target** IELTS Band score?",
        reply_markup=ReplyKeyboardMarkup(
            reply_keyboard, one_time_keyboard=True, input_field_placeholder="Select your target Band"
        ),
    )
    return TARGET_SCORE

async def target_score(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Stores the target score and asks for the weakness."""
    user = update.message.from_user
    target = update.message.text
    context.user_data["target_score"] = target
    logger.info("Target score of %s: %s", user.first_name, target)
    
    reply_keyboard = [["Listening", "Reading"], ["Writing", "Speaking"]]

    await update.message.reply_text(
        f"Aiming for a Band {target} is a great goal! We can get there.\n"
        "Which IELTS module do you find most difficult?",
        reply_markup=ReplyKeyboardMarkup(
            reply_keyboard, one_time_keyboard=True, input_field_placeholder="Select your weakness"
        ),
    )
    return WEAKNESS

async def weakness(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Stores the weakness and asks for the time left."""
    user = update.message.from_user
    weakness = update.message.text
    context.user_data["weakness"] = weakness
    logger.info("Weakness of %s: %s", user.first_name, weakness)

    await update.message.reply_text(
        "I see. Focusing on that will really help your overall score.\n"
        "How much time do you have left until your IELTS exam? (e.g., '2 weeks', '1 month', '5 days')",
        reply_markup=ReplyKeyboardRemove(),
    )
    return TIME_LEFT

async def time_left(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Stores the time left and asks for the plan duration."""
    user = update.message.from_user
    time_left_text = update.message.text
    context.user_data["time_left"] = time_left_text
    logger.info("Time left for %s: %s", user.first_name, time_left_text)

    # Robust parsing Check
    # Extracts the number and multiplies if it's weeks or months
    match = re.search(r"(\d+)", time_left_text)
    if match:
        val = int(match.group(1))
        unit_lower = time_left_text.lower()
        if "month" in unit_lower:
             days_left = val * 30
        elif "week" in unit_lower:
             days_left = val * 7
        else:
             days_left = val # Assumes days if no unit found or explicitly "days"

        # If user explicitly answers with something short (< 7 days), generate immediately
        if days_left < 7:
             await update.message.reply_text("Analyzing your information and creating your study plan...")
             
             level = context.user_data["level"]
             target_score = context.user_data["target_score"]
             weakness = context.user_data["weakness"]
             
             # Generate plan immediately (non-blocking)
             plan = await asyncio.to_thread(generate_study_plan, level, target_score, weakness, time_left_text, days_left)
             
             await send_long_message(
                 update,
                 "Here is your personalized study plan\\:\n\n" + plan,
                 reply_markup=ReplyKeyboardRemove(),
             )
             await update.message.reply_text(
                "Good luck with your studies! Type /start to create a new plan."
             )
             return ConversationHandler.END

    reply_keyboard = [["7 days", "10 days", "30 days"]]
    await update.message.reply_text(
        "Understood. Finally, would you like a 7-day, 10-day, or a 30-day study plan?",
        reply_markup=ReplyKeyboardMarkup(
            reply_keyboard, one_time_keyboard=True, input_field_placeholder="Select duration"
        ),
    )
    return DURATION

async def duration(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Stores the duration and generates the plan."""
    user = update.message.from_user
    duration_text = update.message.text
    context.user_data["duration"] = duration_text
    logger.info("Duration for %s: %s", user.first_name, duration_text)

    # Extract number of days
    match = re.search(r"(\d+)", duration_text)
    days = int(match.group(1)) if match else 7
    
    await update.message.reply_text(f"Creating a {days}-day study plan for you...")
    
    level = context.user_data["level"]
    target_score = context.user_data["target_score"]
    weakness = context.user_data["weakness"]
    time_left = context.user_data["time_left"]

    # Generate plan (non-blocking)
    plan = await asyncio.to_thread(generate_study_plan, level, target_score, weakness, time_left, days)

    await send_long_message(
        update,
        "Here is your personalized study plan\\:\n\n" + plan,
        reply_markup=ReplyKeyboardRemove(),
    )
    
    await update.message.reply_text(
        "Good luck with your studies! Type /start to create a new plan."
    )

    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancels and ends the conversation."""
    user = update.message.from_user
    logger.info("User %s canceled the conversation.", user.first_name)
    await update.message.reply_text(
        "Bye! I hope we can talk again some day.", reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END

def main() -> None:
    """Run the bot."""
    # Create the Application and pass it your bot's token.
    if not TOKEN or TOKEN == "your_token_here":
        print("Error: TELEGRAM_TOKEN not found in .env file.")
        return

    application = Application.builder().token(TOKEN).build()

    # Add conversation handler with the states LEVEL, WEAKNESS, TIME_LEFT, DURATION
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            LEVEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, level)],
            TARGET_SCORE: [MessageHandler(filters.TEXT & ~filters.COMMAND, target_score)],
            WEAKNESS: [MessageHandler(filters.TEXT & ~filters.COMMAND, weakness)],
            TIME_LEFT: [MessageHandler(filters.TEXT & ~filters.COMMAND, time_left)],
            # Fix: Allow any text for duration, not just specific regex
            DURATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, duration)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    application.add_handler(conv_handler)
    
    # Check if we are running on a server (e.g., Render)
    PORT = int(os.environ.get("PORT", "8443"))
    WEBHOOK_URL = os.environ.get("WEBHOOK_URL")

    if WEBHOOK_URL:
        # Running with Webhooks
        print(f"Starting bot with Webhooks on port {PORT}...")
        application.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=TOKEN,
            webhook_url=f"{WEBHOOK_URL}/{TOKEN}"
        )
    else:
        # Running with Polling (local development)
        print("Starting bot with Polling...")
        application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
