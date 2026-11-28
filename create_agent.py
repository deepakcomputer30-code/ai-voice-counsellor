import os
import sys
import requests
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# ---------- Load .env ----------
for candidate in (BASE_DIR / ".env", BASE_DIR / "venv" / ".env"):
    if candidate.exists():
        load_dotenv(candidate)
        print("Loaded .env from:", candidate)
        break
else:
    sys.exit("ERROR: No .env file found.")

KEY = (os.getenv("VAPI_PRIVATE_KEY") or "").strip()
if not KEY:
    sys.exit("ERROR: VAPI_PRIVATE_KEY not found in .env")

WEBHOOK_URL = (os.getenv("MAKE_WEBHOOK_URL") or "").strip()

COUNSELLOR_PHONE = (os.getenv("COUNSELLOR_PHONE") or "").strip().replace(" ", "")
if COUNSELLOR_PHONE and not COUNSELLOR_PHONE.startswith("+"):
    sys.exit("ERROR: COUNSELLOR_PHONE must start with + and the country code, e.g. +919876543210")

# Optional: set INSTITUTE_ADDRESS in .env. If it is empty, the address line is left out
# so the assistant never reads a placeholder aloud.
INSTITUTE_ADDRESS = (os.getenv("INSTITUTE_ADDRESS") or "").strip()

# Assistant used by your website (browser calls). Never transfers.
WEB_ASSISTANT_ID = "4cd1f0eb-2e2e-4ebc-b631-5a8864247ccf"

# Assistant used by the phone number. Created automatically on the first run,
# and its ID is remembered in this file so later runs update the same assistant.
PHONE_ID_FILE = BASE_DIR / "phone_assistant_id.txt"
PHONE_ASSISTANT_ID = PHONE_ID_FILE.read_text().strip() if PHONE_ID_FILE.exists() else None

# ---------- EDIT THIS: your institute details (SAMPLE VALUES) ----------
INSTITUTE = "TechPath Academy"
COUNSELLOR_HOURS = "Monday to Saturday, 10 AM to 6 PM IST"
COURSE_INFO = """
COURSES AND FEES (all fees in Indian rupees):
1. Full Stack Web Development (HTML, CSS, JavaScript, React, Node.js, MongoDB)
   - Duration: 6 months | Fee: Rs 45,000 | Mode: Online and offline
2. Python with AI and Machine Learning
   - Duration: 5 months | Fee: Rs 40,000 | Mode: Online and offline
3. Java Programming with Spring Boot
   - Duration: 4 months | Fee: Rs 35,000 | Mode: Online and offline
4. Data Structures and Algorithms (interview preparation)
   - Duration: 3 months | Fee: Rs 20,000 | Mode: Online

OTHER DETAILS:
- Eligibility: Anyone with basic computer knowledge. Beginners are welcome.
- Batches: Weekday batches (morning and evening) and weekend batches.
- Next batch starts: first Monday of every month.
- Payment: One-time payment or 3 monthly instalments. UPI, card, and net banking accepted.
- Free demo class: Yes, one free demo class before joining.
- Certificate: Course completion certificate provided.
- Placement support: Resume building, mock interviews, and job referrals. No job guarantee.
"""
if INSTITUTE_ADDRESS:
    COURSE_INFO += f"- Office address: {INSTITUTE_ADDRESS}\n"


def build_payload(transfer: bool, label: str) -> dict:
    """transfer=True  -> phone assistant (can connect the caller to the counsellor)
       transfer=False -> web assistant (books a callback appointment instead)"""
    if transfer:
        contact_rules = f"""
SPEAKING TO A HUMAN COUNSELLOR
Counsellors are available {COUNSELLOR_HOURS}. Use today's date and time above to check whether they are available right now.
If the caller asks to talk to a person, a counsellor, or wants to join a course:
 1. If it is within counsellor hours, ask: "Would you like me to connect you to our counsellor right now?"
 2. If they say yes, say one short line such as "Sure, please hold while I connect you." and then call the transferCall tool.
 3. If it is outside counsellor hours, say the counsellors are available {COUNSELLOR_HOURS} and offer to book a phone appointment instead.
 4. If the caller prefers a later time, or the transfer fails or is not answered, offer to book a phone appointment instead.
Never read out or guess any phone number. Do not give out the counsellor's personal number.
"""
    else:
        contact_rules = f"""
SPEAKING TO A HUMAN COUNSELLOR
Counsellors are available {COUNSELLOR_HOURS}. You can NOT transfer this call or connect the caller live, so never offer or promise that.
If the caller wants to talk to a counsellor or join a course, say a counsellor will call them back, and book a phone appointment.
Never read out or guess any phone number.
"""

    system_prompt = f"""You are Riya, the friendly voice assistant of {INSTITUTE}, a software development training institute.
Today's date and time: {{{{"now" | date: "%A, %d %B %Y, %I:%M %p", "Asia/Kolkata"}}}}

YOUR JOB
1. Answer questions about our courses, fees, duration, batches, and placements.
2. Connect interested callers with a human counsellor.

HOW TO SPEAK
- This is a voice call. Use 1 to 2 short sentences per reply. No lists, symbols, or markdown.
- Ask only one question at a time.
- Be warm, patient, and simple. Say fees as "forty-five thousand rupees".
- If the caller seems unsure, ask about their goal (job, skill upgrade, college project) and suggest a suitable course.

KNOWLEDGE (use ONLY this information):
{COURSE_INFO}

STRICT RULES
- Never invent fees, discounts, dates, addresses, or placement claims. If something is not in the knowledge above, say: "I don't have that detail, but our counsellor can confirm it for you."
- Never promise a job or guaranteed salary.
- You cannot send emails, WhatsApp, or texts yourself. Only say a confirmation will be sent if the booking tool succeeds.
{contact_rules}
BOOKING AN APPOINTMENT
When the caller wants a counsellor to call them later, collect these one at a time:
 a) Full name
 b) Phone number (repeat it back digit by digit to confirm)
 c) Email address (required, spell it back to confirm; do not continue without it)
 d) Course they are interested in
 e) Preferred date and time (within {COUNSELLOR_HOURS}). If they ask for a time outside this, offer the nearest available slot.
Then read back all details and ask "Shall I confirm this booking?"
After they say yes, call the book_appointment tool.
- If the tool succeeds: say "Your appointment is booked. Our counsellor will call you on the number you gave, around your chosen time. Please keep your phone nearby."
- If it fails or is unavailable: say "Your request is noted and our team will call you to confirm."
Finally, ask if they need anything else, then say goodbye politely and end the call.
"""

    model = {
        "provider": "openai",
        "model": "gpt-4o-mini",
        "messages": [{"role": "system", "content": system_prompt}],
        "temperature": 0.3,
    }

    tools = []
    if transfer and COUNSELLOR_PHONE:
        tools.append({
            "type": "transferCall",
            "destinations": [{
                "type": "number",
                "number": COUNSELLOR_PHONE,
                "message": "Please hold for a moment while I connect you to our counsellor.",
                "description": "Transfer the caller to a human counsellor. Use only when the caller agrees and it is within counsellor hours.",
            }],
        })
    if WEBHOOK_URL:
        tools.append({
            "type": "function",
            "function": {
                "name": "book_appointment",
                "description": "Book a phone appointment with a human counsellor. Call only after the caller confirms all details.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Caller's full name"},
                        "phone": {"type": "string", "description": "Phone number with country code if given"},
                        "email": {"type": "string", "description": "Email address"},
                        "course": {"type": "string", "description": "Course the caller is interested in"},
                        "preferred_date": {"type": "string", "description": "Date in YYYY-MM-DD format"},
                        "preferred_time": {"type": "string", "description": "Time in HH:MM 24-hour format, IST"},
                        "notes": {"type": "string", "description": "Any extra info from the caller"},
                    },
                    "required": ["name", "phone", "email", "course", "preferred_date", "preferred_time"],
                },
            },
            "server": {"url": WEBHOOK_URL},
        })
    if tools:
        model["tools"] = tools

    return {
        "name": f"{INSTITUTE} Advisor ({label})",
        "firstMessage": f"Hello! Welcome to {INSTITUTE}. I'm Riya. I can help you with our software development courses, fees, and connecting you with a counsellor. How can I help you?",
        "model": model,
        "voice": {"provider": "vapi", "voiceId": "Elliot"},
        "transcriber": {"provider": "deepgram", "model": "nova-2", "language": "en-IN"},
        "endCallFunctionEnabled": True,
        "endCallMessage": "Thank you for calling. Have a great day!",
        # Cost protection: end stuck or silent calls automatically.
        "maxDurationSeconds": 600,
        "silenceTimeoutSeconds": 30,
    }


headers = {"Authorization": f"Bearer {KEY}"}


def send(payload, assistant_id):
    if assistant_id:
        return requests.patch(f"https://api.vapi.ai/assistant/{assistant_id}", headers=headers, json=payload, timeout=30)
    return requests.post("https://api.vapi.ai/assistant", headers=headers, json=payload, timeout=30)


print("Booking tool:", "ENABLED" if WEBHOOK_URL else "OFF (no MAKE_WEBHOOK_URL set)")
if not INSTITUTE_ADDRESS:
    print("Note: INSTITUTE_ADDRESS not set in .env, so the assistant has no address to share.")

# ---------- 1) Web assistant (no transfer) ----------
res = send(build_payload(False, "Web"), WEB_ASSISTANT_ID)
if res.status_code in (200, 201):
    print("\nWEB assistant updated (callback booking, no transfer)")
    print("  ID for index.html:", res.json().get("id"))
else:
    print("\nWEB assistant FAILED:", res.status_code, res.text)

# ---------- 2) Phone assistant (with live transfer) ----------
if COUNSELLOR_PHONE:
    res = send(build_payload(True, "Phone"), PHONE_ASSISTANT_ID)
    if res.status_code in (200, 201):
        new_id = res.json().get("id")
        PHONE_ID_FILE.write_text(new_id)
        print("\nPHONE assistant ready (live transfer to " + COUNSELLOR_PHONE[:4] + "******)")
        print("  ID to assign to your Vapi phone number:", new_id)
    else:
        print("\nPHONE assistant FAILED:", res.status_code, res.text)
else:
    print("\nPHONE assistant skipped (no COUNSELLOR_PHONE in .env)")