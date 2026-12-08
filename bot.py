import os
import threading
import time
from io import BytesIO
from flask import Flask
import requests

BOT_NAME = "Noor bot"
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
PORT = int(os.environ.get("PORT", 10000))

app = Flask(__name__)
http = requests.Session()
chat_histories = {}


@app.route("/")
def home():
    return f"{BOT_NAME} is alive and running!", 200


def run_web_server():
    app.run(host="0.0.0.0", port=PORT, use_reloader=False)


def send_typing_action(chat_id: int):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendChatAction"
    try:
        http.post(url, json={"chat_id": chat_id, "action": "typing"}, timeout=5)
    except Exception:
        pass


def send_telegram_message(chat_id: int, text: str):
    safe_text = text[:4000] + "..." if len(text) > 4000 else text
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        http.post(
            url,
            json={"chat_id": chat_id, "text": safe_text},
            timeout=(5, 15),
        )
    except Exception as e:
        print("sendMessage error:", e)


def send_telegram_photo(chat_id: int, image_bytes: bytes, caption: str = ""):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    try:
        files = {"photo": ("noor_bot_image.png", BytesIO(image_bytes), "image/png")}
        data = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1000]
        http.post(url, data=data, files=files, timeout=(5, 25))
    except Exception as e:
        print("sendPhoto error:", e)
        send_telegram_message(chat_id, "ছবি পাঠাতে সমস্যা হয়েছে।")


def send_telegram_voice(chat_id: int, audio_bytes: bytes, caption: str = ""):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVoice"
    try:
        files = {"voice": ("noor_bot_voice.ogg", BytesIO(audio_bytes), "audio/ogg")}
        data = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1000]
        http.post(url, data=data, files=files, timeout=(5, 25))
    except Exception as e:
        print("sendVoice error:", e)
        send_telegram_message(chat_id, "ভয়েস পাঠাতে সমস্যা হয়েছে।")


def generate_image_bytes(prompt: str):
    """ইমেজ জেনারেট করার ফাংশন (ইমেজ API যুক্ত করলে বাইটস রিটার্ন করবে)।"""
    return None


def generate_voice_bytes(text: str):
    """ভয়েস/অডিও জেনারেট করার ফাংশন (TTS API যুক্ত করলে বাইটস রিটার্ন করবে)।"""
    return None


def ask_gemini_with_history(chat_id: int, user_text: str) -> str:
    history = chat_histories.setdefault(chat_id, [])
    history.append({"role": "user", "parts": [{"text": user_text}]})

    recent_history = history[-6:]

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "contents": recent_history,
        "generationConfig": {
            "maxOutputTokens": 600,
            "temperature": 0.7,
        },
    }

    try:
        res = http.post(url, json=payload, timeout=(5, 20))
        data = res.json()

        if res.status_code != 200:
            history.pop()
            err_msg = data.get("error", {}).get("message", "Unknown error")
            return f"Gemini API Error: {err_msg}"

        candidates = data.get("candidates", [])
        if not candidates:
            history.pop()
            return "দুঃখিত, কোনো উত্তর তৈরি করা যায়নি।"

        parts = candidates[0].get("content", {}).get("parts", [])
        reply_text = "".join(p.get("text", "") for p in parts).strip()

        if not reply_text:
            history.pop()
            return "দুঃখিত, কোনো উত্তর তৈরি করা যায়নি।"

        history.append({"role": "model", "parts": [{"text": reply_text}]})
        return reply_text
    except Exception as e:
        if history and history[-1].get("role") == "user":
            history.pop()
        return f"কানেকশন এরর: {e}"


def handle_text_message(chat_id: int, text: str):
    clean_text = text.strip()

    if clean_text == "/start":
        send_telegram_message(
            chat_id,
            f"স্বাগতম! আমি {BOT_NAME}।\n"
            "• যেকোনো প্রশ্ন বা মেসেজ লিখুন\n"
            "• /clear — চ্যাট হিস্টোরি মুছুন\n"
            "• /img <প্রম্পট> — ফটো কমান্ড\n"
            "• /voice <টেক্সট> — ভয়েস কমান্ড",
        )
        return

    if clean_text == "/clear":
        chat_histories[chat_id] = []
        send_telegram_message(chat_id, "আপনার আগের চ্যাট হিস্টোরি মুছে ফেলা হয়েছে।")
        return

    if clean_text.startswith("/img"):
        prompt = clean_text[4:].strip()
        if not prompt:
            send_telegram_message(chat_id, "ব্যবহার: /img একটি সুন্দর সূর্যাস্তের ছবি")
            return

        img_bytes = generate_image_bytes(prompt)
        if img_bytes:
            send_telegram_photo(chat_id, img_bytes, caption=prompt)
        else:
            send_telegram_message(
                chat_id,
                f"{BOT_NAME}-এ এখনো ইমেজ জেনারেশন API যুক্ত করা হয়নি, তাই ফটো তৈরি করা যাচ্ছে না।",
            )
        return

    if clean_text.startswith("/voice"):
        voice_text = clean_text[6:].strip()
        if not voice_text:
            send_telegram_message(chat_id, "ব্যবহার: /voice আসসালামু আলাইকুম")
            return

        audio_bytes = generate_voice_bytes(voice_text)
        if audio_bytes:
            send_telegram_voice(chat_id, audio_bytes)
        else:
            send_telegram_message(
                chat_id,
                f"{BOT_NAME}-এ এখনো ভয়েস/TTS API যুক্ত করা হয়নি, তাই অডিও তৈরি করা যাচ্ছে না।",
            )
        return

    send_typing_action(chat_id)
    reply = ask_gemini_with_history(chat_id, clean_text)
    send_telegram_message(chat_id, reply)


def poll_telegram():
    offset = None
    while True:
        try:
            params = {"timeout": 15}
            if offset is not None:
                params["offset"] = offset

            res = http.get(
                f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
                params=params,
                timeout=(5, 25),
            )
            data = res.json()

            if data.get("ok"):
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    msg = update.get("message") or update.get("edited_message")
                    if not msg or not msg.get("text"):
                        continue

                    chat_id = msg["chat"]["id"]
                    threading.Thread(
                        target=handle_text_message,
                        args=(chat_id, msg["text"]),
                        daemon=True,
                    ).start()
        except Exception as e:
            print("Polling error:", e)
            time.sleep(2)


if __name__ == "__main__":
    if not BOT_TOKEN or not GEMINI_API_KEY:
        raise ValueError(
            "BOT_TOKEN এবং GEMINI_API_KEY অবশ্যই Render Environment Variables-এ সেট করতে হবে।"
        )

    print(f"Starting {BOT_NAME} with {MODEL_NAME} on port {PORT}...")
    threading.Thread(target=run_web_server, daemon=True).start()
    poll_telegram()