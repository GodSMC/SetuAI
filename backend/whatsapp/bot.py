# ============================================================
# whatsapp_bot.py — Setu AI WhatsApp Bot
# This file runs a Flask web server that receives WhatsApp
# messages via Twilio and replies with scheme information.
# ============================================================

import sys                          # To add twilio install path
import json                         # To read schemes.json

# Twilio was installed to a shorter path to avoid Windows long-path errors.
# This line tells Python where to find the twilio package.
sys.path.insert(0, r"C:\Users\ADMIN\twilio_pkg")

from flask import Flask, request    # Flask web framework
from twilio.twiml.messaging_response import MessagingResponse  # Twilio reply helper

# --- Load scheme data from the JSON file ---
# We open the file once when the server starts.
with open("schemes.json", "r", encoding="utf-8") as file:
    SCHEMES = json.load(file)

# --- Create the Flask app ---
app = Flask(__name__)


def format_scheme_details(scheme):
    """
    Take a scheme dict and return a nicely formatted text string.
    WhatsApp doesn't support Markdown bold (*text*) well in all
    phones, so we use plain text with emojis for clarity.
    """
    # Join list items with bullet points
    eligibility_text = "\n".join([f"  ✅ {item}" for item in scheme["eligibility"]])
    documents_text = "\n".join([f"  📄 {item}" for item in scheme["documents"]])

    # Build the full message
    message = (
        f"{scheme['emoji']} {scheme['name']}\n"
        f"{'─' * 30}\n\n"
        f"📋 Eligibility:\n{eligibility_text}\n\n"
        f"💰 Benefit:\n  {scheme['benefit']}\n\n"
        f"📂 Documents Needed:\n{documents_text}\n\n"
        f"💡 Reply with a keyword or number to search more schemes."
    )
    return message


def get_menu_text():
    """
    Build the numbered menu text that WhatsApp users see first.
    They reply with a number (1, 2, 3, 4) to pick an option.
    """
    menu = (
        "🇮🇳 Namaste! Welcome to *Setu AI* 🤖\n\n"
        "I can help you find government scheme info.\n\n"
        "Reply with a *number* to choose:\n\n"
    )

    # Add each scheme as a numbered option
    for index, scheme in enumerate(SCHEMES, start=1):
        menu += f"  {index}️⃣  {scheme['emoji']} {scheme['name']}\n"

    # Add the human help option
    menu += f"  4️⃣  🙋 Talk to Human Helper\n"
    menu += "\nOr just *type a keyword* like 'farmer', 'scholarship', or 'hospital'."

    return menu


def search_schemes_by_keyword(user_text):
    """
    Search all schemes for keyword matches.
    Takes the user's message, lowercases it, and checks if any
    keyword from any scheme appears in the message.
    Returns a list of matching scheme dicts.
    """
    user_text_lower = user_text.lower()
    matched_schemes = []

    for scheme in SCHEMES:
        for keyword in scheme["keywords"]:
            if keyword in user_text_lower:
                if scheme not in matched_schemes:
                    matched_schemes.append(scheme)
                break  # No need to check more keywords for this scheme

    return matched_schemes


def get_fallback_text():
    """
    Return a friendly message when no scheme matches the user's input.
    Includes the helpline number and CSC suggestion.
    """
    return (
        "🤔 Sorry, I couldn't find a matching scheme.\n\n"
        "Here's what you can do:\n"
        "  📞 Call helpline: 155261\n"
        "  🏢 Visit your nearest Common Service Centre\n\n"
        "💡 Try typing a keyword like:\n"
        "  'farmer', 'scholarship', 'hospital',\n"
        "  'kisan', 'padhai', 'ilaj'\n\n"
        "Or reply 'menu' to see all options."
    )


def get_human_help_text():
    """
    Return the human help message with helpline and CSC info.
    """
    return (
        "🙋 Talk to a Human Helper\n\n"
        "📞 Call the government helpline: 155261\n"
        "🏢 Visit your nearest Common Service Centre (CSC)\n"
        "🌐 Find a CSC near you: locator.csccloud.in\n\n"
        "💡 Reply 'menu' to go back."
    )


# ============================================================
# WHATSAPP WEBHOOK ENDPOINT
# Twilio sends incoming WhatsApp messages here as POST requests.
# ============================================================

@app.route("/whatsapp", methods=["POST"])
def whatsapp_webhook():
    """
    This function runs every time someone sends a WhatsApp message.
    Twilio forwards the message here, and we reply using TwiML.
    """
    # Get the message text sent by the user
    incoming_msg = request.values.get("Body", "").strip()

    # Create a Twilio MessagingResponse object to build our reply
    resp = MessagingResponse()
    msg = resp.message()

    # --- Check if user typed a number (menu selection) ---
    if incoming_msg == "1":
        # PM Kisan
        msg.body(format_scheme_details(SCHEMES[0]))

    elif incoming_msg == "2":
        # National Scholarship
        msg.body(format_scheme_details(SCHEMES[1]))

    elif incoming_msg == "3":
        # Ayushman Bharat
        msg.body(format_scheme_details(SCHEMES[2]))

    elif incoming_msg == "4":
        # Human help
        msg.body(get_human_help_text())

    elif incoming_msg.lower() in ["hi", "hello", "menu", "start", "namaste"]:
        # Show the main menu for greeting words
        msg.body(get_menu_text())

    else:
        # --- Try keyword matching ---
        matches = search_schemes_by_keyword(incoming_msg)

        if matches:
            # Found matches — send details of each matching scheme
            reply_text = ""
            for scheme in matches:
                reply_text += format_scheme_details(scheme) + "\n\n"
            msg.body(reply_text.strip())
        else:
            # No match — send fallback message
            msg.body(get_fallback_text())

    # Return the TwiML response (Twilio reads this and sends the reply)
    return str(resp)


# ============================================================
# START THE FLASK SERVER
# ============================================================
if __name__ == "__main__":
    print("✅ Setu AI WhatsApp Bot is running on http://localhost:5000")
    print("   Webhook URL: http://localhost:5000/whatsapp")
    print("   Press Ctrl+C to stop.\n")

    # debug=True shows errors in the terminal (helpful for beginners)
    app.run(port=5000, debug=True)
