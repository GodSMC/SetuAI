# ============================================================
# telegram_bot.py — Setu AI Telegram Bot
# Features: JSON schemes, Local FAQs, Safe LLM, Voice Notes!
# ============================================================

import json
import os
import telebot
from telebot import types

# Audio & AI Libraries
import static_ffmpeg
from pydub import AudioSegment
import speech_recognition as sr
import google.generativeai as genai

from config import TELEGRAM_BOT_TOKEN, GEMINI_API_KEY

# --- 1. INITIALIZATION & SAFETY ---
# Adds ffmpeg to PATH so pydub can convert audio on Windows
static_ffmpeg.add_paths()

# Layer 3: Safe LLM Configuration
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    gemini_model = genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=(
            "You are Setu AI, an assistant for Indian government schemes. "
            "You must NEVER invent scheme rules, money amounts, or application steps. "
            "If a user asks for help APPLYING, UPLOADING documents, or fixing an account error, "
            "your ONLY response must be: '🏢 For this action, please visit your nearest Common Service Centre (CSC) or call 155261. I cannot process applications on your behalf.' "
            "If asked about eligibility, rely ONLY on verified facts. If unsure, say 'Please verify this with a CSC agent at locator.csccloud.in.' "
            "Keep answers under 50 words. If unrelated to civic help, politely redirect."
        ),
        # CRITICAL: Near-zero temperature prevents hallucinations
        generation_config=genai.types.GenerationConfig(
            temperature=0.1, 
            max_output_tokens=150
        )
    )
else:
    gemini_model = None

# --- 2. DATA LOADING ---
with open("schemes.json", "r", encoding="utf-8") as file:
    SCHEMES = json.load(file)

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)
user_memory = {}

# Layer 2: Local FAQ Dictionary (~10 entries)
FAQ_DATA = {
    ("csc", "common service centre", "center", "kendra"): "🏢 *Common Service Centre (CSC)* is an access point for electronic services in villages. Find one nearby: locator.csccloud.in",
    ("helpline", "call", "phone", "number", "155261"): "📞 *Important Helplines:*\n• Govt Schemes (MyGov): 155261\n• PM Kisan: 155261 / 1800-11-6182\n• Ayushman Bharat: 14555",
    ("apply", "how to apply", "register"): "💻 To apply for most schemes, visit your nearest CSC with your Aadhaar Card, or check the specific scheme's official portal.",
    ("ration card", "rashan"): "🍚 *Ration Card* applications are managed by state governments. Visit your state's food portal or nearest CSC with Aadhaar and income certificate.",
    ("pension", "vridh", "old age"): "👴 The National Social Assistance Programme provides pensions to the elderly, widows, and persons with disabilities. Apply via your local Gram Panchayat or CSC.",
    ("aadhaar", "adhar", "uidai"): "📄 Update your Aadhaar details (mobile number, address) at your nearest Aadhaar Seva Kendra or CSC.",
    ("scholarship portal", "nsp"): "🎓 The National Scholarship Portal (NSP) is at scholarships.gov.in. You can apply for Pre-Matric and Post-Matric scholarships there.",
    ("ayushman card", "health card"): "🏥 Verify Ayushman eligibility on mera.pmjay.gov.in. If eligible, visit an empanelled hospital or CSC with your Aadhaar.",
    ("pan card", "pancard"): "💳 *PAN Card* can be applied online via the NSDL website, or at any CSC.",
    ("income certificate", "aay praman"): "📜 *Income Certificates* are essential for schemes. Apply at your local Tehsil office or via your state e-District portal."
}

# --- 3. UI HELPERS ---
def get_main_menu_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    for index, scheme in enumerate(SCHEMES):
        keyboard.add(types.InlineKeyboardButton(
            text=f"{scheme['emoji']} {scheme['name']}",
            callback_data=f"scheme_{index}"
        ))
    keyboard.add(types.InlineKeyboardButton(text="🙋 Talk to Human Helper", callback_data="human_help"))
    return keyboard

def get_home_button_markup():
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu"))
    return markup

def format_scheme_details(scheme):
    eligibility_text = "\n".join([f"  ✅ {item}" for item in scheme["eligibility"]])
    documents_text = "\n".join([f"  📄 {item}" for item in scheme["documents"]])
    return (f"{scheme['emoji']} *{scheme['name']}*\n{'─' * 30}\n\n"
            f"*📋 Eligibility:*\n{eligibility_text}\n\n"
            f"*💰 Benefit:*\n  {scheme['benefit']}\n\n"
            f"*📂 Documents Needed:*\n{documents_text}\n\n"
            f"💡 _Type any keyword to search more schemes._")

def remember_user_role(chat_id, text):
    text_lower = text.lower()
    if any(w in text_lower for w in ["farmer", "kisan", "kheti", "farming", "krishi"]):
        user_memory[chat_id] = {"role": "farmer"}
    elif any(w in text_lower for w in ["student", "padhai", "vidyarthi", "college", "school"]):
        user_memory[chat_id] = {"role": "student"}

def get_personalised_greeting(chat_id):
    role = user_memory.get(chat_id, {}).get("role", "")
    if role == "farmer": return "🌾 We remember you are a farmer! "
    elif role == "student": return "🎓 We remember you are a student! "
    return ""


# --- 4. THE 3-LAYER QUERY PROCESSOR ---
def process_user_query(chat_id, user_text, greeting=""):
    try:
        bot.send_chat_action(chat_id, 'typing')
        remember_user_role(chat_id, user_text)
        user_text_lower = user_text.lower()
        
        # Layer 1: Schemes.json Matches (Highest Priority)
        matches = [s for s in SCHEMES if any(k in user_text_lower for k in s["keywords"])]
        if matches:
            if greeting: bot.send_message(chat_id, greeting)
            for scheme in matches:
                bot.send_message(chat_id, format_scheme_details(scheme), parse_mode="Markdown", reply_markup=get_home_button_markup())
            return

        # Layer 2: Local FAQ Dictionary
        for keywords, answer in FAQ_DATA.items():
            if any(k in user_text_lower for k in keywords):
                if greeting: bot.send_message(chat_id, greeting)
                bot.send_message(chat_id, answer, parse_mode="Markdown", reply_markup=get_home_button_markup())
                return

        # Layer 3: Safe LLM (Gemini)
        if gemini_model:
            try:
                response = gemini_model.generate_content(user_text)
                if response.text:
                    if greeting: bot.send_message(chat_id, greeting)
                    bot.send_message(chat_id, response.text + "\n\n✨ _Answered by AI_", parse_mode="Markdown", reply_markup=get_home_button_markup())
                    return
            except Exception as e:
                print(f"Gemini API Error: {e}") # Fails silently to fallback
                pass

        # Fallback (If all 3 layers fail or no Gemini key)
        fallback_text = (
            "🤔 Sorry, I couldn't find a matching scheme or answer.\n\n"
            "Here's what you can do:\n"
            "  📞 Call helpline: *155261*\n"
            "  🏢 Visit your nearest *Common Service Centre*\n\n"
            "💡 Or try typing a keyword like:\n"
            "  'farmer', 'scholarship', 'hospital'"
        )
        bot.send_message(chat_id, fallback_text, parse_mode="Markdown", reply_markup=get_home_button_markup())

    except Exception as e:
        print(f"Processing error: {e}")


# --- 5. HANDLERS ---
@bot.message_handler(commands=["start", "help"])
def handle_start_help(message):
    try:
        chat_id = message.chat.id
        bot.send_chat_action(chat_id, 'typing')
        
        if message.text == "/help":
            help_text = ("🤖 *What can Setu AI do?*\n\n"
                         "1️⃣ *Search Schemes:* Type keywords like 'kisan' or 'hospital'.\n"
                         "2️⃣ *Voice Notes:* Send a voice message in Hindi or English!\n"
                         "3️⃣ *General Help:* Ask about 'ration card', 'helpline', or 'CSC'.\n\n"
                         "Click 🏠 Main Menu to see all schemes!")
            bot.send_message(chat_id, help_text, parse_mode="Markdown", reply_markup=get_home_button_markup())
            return
            
        greeting = get_personalised_greeting(chat_id)
        welcome_text = (f"🇮🇳 *Namaste! Welcome to Setu AI* 🤖\n\n{greeting}"
                        f"I can help you find information about government schemes.\n\n"
                        f"👇 *Tap a button below* to learn about a scheme,\n"
                        f"or just *type a keyword* like 'farmer' or 'scholarship'.")
        bot.send_message(chat_id, welcome_text, parse_mode="Markdown", reply_markup=get_main_menu_keyboard())
    except Exception as e:
        print(f"Start/Help error: {e}")


@bot.callback_query_handler(func=lambda call: True)
def handle_button_click(call):
    try:
        chat_id = call.message.chat.id
        if call.data == "main_menu":
            bot.send_message(chat_id, "🇮🇳 *Main Menu:*\nChoose an option below or type a query:", parse_mode="Markdown", reply_markup=get_main_menu_keyboard())
        elif call.data == "human_help":
            human_text = ("🙋 *Talk to a Human Helper*\n\n📞 Call the government helpline: *155261*\n"
                          "🏢 Visit your nearest *Common Service Centre (CSC)*\n🌐 Find a CSC near you: locator.csccloud.in")
            bot.send_message(chat_id, human_text, parse_mode="Markdown", reply_markup=get_home_button_markup())
        elif call.data.startswith("scheme_"):
            scheme_index = int(call.data.split("_")[1])
            bot.send_message(chat_id, format_scheme_details(SCHEMES[scheme_index]), parse_mode="Markdown", reply_markup=get_home_button_markup())
        bot.answer_callback_query(call.id)
    except Exception as e:
        print(f"Callback error: {e}")


@bot.message_handler(content_types=["voice"])
def handle_voice_message(message):
    chat_id = message.chat.id
    ogg_path = f"temp_{chat_id}.ogg"
    wav_path = f"temp_{chat_id}.wav"
    
    try:
        bot.send_chat_action(chat_id, 'record_voice')
        
        # 1. Download voice note
        file_info = bot.get_file(message.voice.file_id)
        downloaded_file = bot.download_file(file_info.file_path)
        with open(ogg_path, 'wb') as f:
            f.write(downloaded_file)
            
        # 2. Convert to wav using pydub & ffmpeg
        audio = AudioSegment.from_file(ogg_path, format="ogg")
        audio.export(wav_path, format="wav")
        
        # 3. Transcribe using SpeechRecognition
        r = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = r.record(source)
            
        try:
            transcript = r.recognize_google(audio_data, language="hi-IN")
        except Exception:
            try:
                transcript = r.recognize_google(audio_data, language="en-IN")
            except Exception:
                raise Exception("Speech unrecognized in both languages.")
                
        # Send transcript to user & route to pipeline
        bot.send_message(chat_id, f"🎙️ *You said:* {transcript}", parse_mode="Markdown")
        process_user_query(chat_id, transcript)
        
    except Exception as e:
        print(f"Voice Note Error: {e}")
        bot.reply_to(message, "🎙️ Sorry, I can't understand this voice message right now.\n\n💡 *Tip:* Tap the 🎤 microphone icon on your keyboard to *type by voice* — that works great!\n\nOr tap a button from the /start menu.", parse_mode="Markdown", reply_markup=get_home_button_markup())
    finally:
        # Zero-crash Cleanup
        if os.path.exists(ogg_path): os.remove(ogg_path)
        if os.path.exists(wav_path): os.remove(wav_path)


@bot.message_handler(func=lambda message: True)
def handle_text_message(message):
    greeting = get_personalised_greeting(message.chat.id)
    process_user_query(message.chat.id, message.text, greeting)


if __name__ == "__main__":
    print("✅ Setu AI Telegram Bot is running!")
    print("   Press Ctrl+C to stop.\n")
    bot.infinity_polling(skip_pending=True)
