from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
import re
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime

app = FastAPI(title="Kiranakhata Voice")

customers = {
    "Ramesh Sharma": {"balance": 500, "phone": "+91 98765 43210", "history": ["₹500 opening balance"]},
    "Suresh Patel": {"balance": 320, "phone": "+91 98234 11223", "history": ["₹320 monthly groceries"]},
    "Anita Verma": {"balance": 0, "phone": "+91 98111 22334", "history": ["Settled"]},
    "Mohan Rao": {"balance": 850, "phone": "+91 98490 55667", "history": ["₹850 pulses & oil"]},
    "Deepak Yadav": {"balance": 190, "phone": "+91 98330 77889", "history": ["₹190 milk & bread"]},
}

LOCAL_NAMES = {
    "Ramesh Sharma": {"en-IN": "Ramesh Sharma", "te-IN": "రమేష్ శర్మ", "hi-IN": "रमेश शर्मा", "ta-IN": "ரமேஷ் சர்மா", "kn-IN": "ರಮೇಶ್ ಶರ್ಮಾ", "mr-IN": "रमेश शर्मा"},
    "Suresh Patel": {"en-IN": "Suresh Patel", "te-IN": "సురేష్ పటేల్", "hi-IN": "सुरेश पटेल", "ta-IN": "சுரேஷ் படேல்", "kn-IN": "ಸುರೇಶ್ ಪಟೇಲ್", "mr-IN": "सुरेश पटेल"},
    "Anita Verma": {"en-IN": "Anita Verma", "te-IN": "అనిత వర్మ", "hi-IN": "अनीता वर्मा", "ta-IN": "அனிதா வர்மா", "kn-IN": "ಅನಿತಾ ವರ್ಮಾ", "mr-IN": "अनिता वर्मा"},
    "Mohan Rao": {"en-IN": "Mohan Rao", "te-IN": "మోహన్ రావు", "hi-IN": "मोहन राव", "ta-IN": "மோகன் ராவ்", "kn-IN": "ಮೋಹನ್ ರಾವ್", "mr-IN": "मोहन राव"},
    "Deepak Yadav": {"en-IN": "Deepak Yadav", "te-IN": "దీపక్ యాదవ్", "hi-IN": "दीपक यादव", "ta-IN": "தீபக் யாதவ்", "kn-IN": "ದೀಪಕ್ ಯಾದವ್", "mr-IN": "दीपक यादव"},
}

reorder_list = ["Toor Dal (5kg)", "Sunflower Oil (1L pouches)", "Amul Butter", "Surf Excel"]
undo_stack = []
whatsapp_logs = []

TEMPLATES = {
    "en-IN": {
        "credit": "Got it! Added {amt} rupees to {name}'s khata. Total balance due is now {bal} rupees.",
        "payment": "Thank you! Recorded {amt} rupees cash from {name}. Remaining balance is {bal} rupees.",
        "balance": "{name} has a pending balance of {bal} rupees.",
        "reorder_add": "Also added {item} to your reorder list.",
        "reorder_read": "Today's reorder list has: {items}.",
        "undo": "No problem, cancelled the last entry: {desc}.",
        "empty_undo": "Nothing to undo right now.",
        "clarify": "I found more than one customer: {names}. Please say the full name.",
        "fallback": "Sorry, I did not catch that clearly. You can say: Add 145 rupees to Ramesh Sharma, or How much does Ramesh owe?"
    },
    "te-IN": {
        "credit": "సరే అండీ! {name} గారి ఖాతాలో {amt} రూపాయలు రాశాను. ఇప్పుడు మొత్తం బాకీ {bal} రూపాయలు ఉంది.",
        "payment": "ధన్యవాదాలు అండీ! {name} గారు ఇచ్చిన {amt} రూపాయలు జమ చేశాను. మిగిలిన బాకీ {bal} రూపాయలు.",
        "balance": "{name} గారి మొత్తం బాకీ {bal} రూపాయలు ఉంది.",
        "reorder_add": "{item} ని ఆర్డర్ లిస్ట్ లో జత చేశాను.",
        "reorder_read": "ఈ రోజు ఆర్డర్ లిస్ట్ లో ఇవి ఉన్నాయి: {items}.",
        "undo": "సరే అండీ, చివరి ఎంట్రీ రద్దు చేశాను.",
        "empty_undo": "రద్దు చేయడానికి ఏమీ లేదు.",
        "clarify": "ఒకరి కంటే ఎక్కువ మంది ఉన్నారు: {names}. దయచేసి పూర్తి పేరు చెప్పండి.",
        "fallback": "క్షమించండి, సరిగ్గా అర్థం కాలేదు. ఉదాహరణకు: రమేష్ ఖాతాలో 145 రూపాయలు వేయి అని చెప్పండి."
    },
    "hi-IN": {
        "credit": "जी बिल्कुल! {name} के खाते में {amt} रुपये लिख दिए हैं। अब कुल बाकी {bal} रुपये है।",
        "payment": "बहुत बढ़िया! {name} से {amt} रुपये नकद जमा कर लिए हैं। अब बाकी {bal} रुपये है।",
        "balance": "{name} का कुल बाकी {bal} रुपये है।",
        "reorder_add": "साथ ही {item} को ऑर्डर लिस्ट में जोड़ दिया है।",
        "reorder_read": "आज की ऑर्डर लिस्ट में ये सामान है: {items}।",
        "undo": "ठीक है, आखिरी एंट्री हटा दी है।",
        "empty_undo": "अभी हटाने के लिए कोई एंट्री नहीं है।",
        "clarify": "एक से ज्यादा नाम मिले हैं: {names}। कृपया पूरा नाम बोलें।",
        "fallback": "माफ़ कीजिए, समझ नहीं आया। ऐसे बोलें: रमेश के खाते में 145 रुपये लिख दो।"
    },
    "ta-IN": {
        "credit": "சரிங்க! {name} கணக்கில் {amt} ரூபாய் சேர்த்துவிட்டேன். மொத்த பாக்கி {bal} ரூபாய்.",
        "payment": "நன்றி! {name} கொடுத்த {amt} ரூபாய் வரவு வைத்துவிட்டேன். மீதி பாக்கி {bal} ரூபாய்.",
        "balance": "{name} அவர்களின் மொத்த பாக்கி {bal} ரூபாய்.",
        "reorder_add": "{item} பொருளை ஆர்டர் பட்டியலில் சேர்த்துவிட்டேன்.",
        "reorder_read": "இன்றைய ஆர்டர் பட்டியலில் உள்ளவை: {items}.",
        "undo": "சரிங்க, கடைசி பதிவை நீக்கிவிட்டேன்.",
        "empty_undo": "நீக்குவதற்கு பதிவு எதுவும் இல்லை.",
        "clarify": "ஒன்றுக்கு மேற்பட்ட பெயர்கள் உள்ளன: {names}. முழுப் பெயரைச் சொல்லவும்.",
        "fallback": "மன்னிக்கவும், புரியவில்லை. ரமேஷ் கணக்கில் 145 ரூபாய் சேர் என்று சொல்லவும்."
    },
    "kn-IN": {
        "credit": "ಸರಿ! {name} ಖಾತೆಗೆ {amt} ರೂಪಾಯಿ ಸೇರಿಸಿದ್ದೇನೆ. ಒಟ್ಟು ಬಾಕಿ {bal} ರೂಪಾಯಿ ಇದೆ.",
        "payment": "ಧನ್ಯವಾದಗಳು! {name} ಕೊಟ್ಟ {amt} ರೂಪಾಯಿ ಜಮಾ ಮಾಡಿದ್ದೇನೆ. ಉಳಿದ ಬಾಕಿ {bal} ರೂಪಾಯಿ.",
        "balance": "{name} ಅವರ ಒಟ್ಟು ಬಾಕಿ {bal} ರೂಪಾಯಿ ಇದೆ.",
        "reorder_add": "{item} ಅನ್ನು ಆರ್ಡರ್ ಪಟ್ಟಿಗೆ ಸೇರಿಸಿದ್ದೇನೆ.",
        "reorder_read": "ಇಂದಿನ ಆರ್ಡರ್ ಪಟ್ಟಿಯಲ್ಲಿ ಇವುಗಳಿವೆ: {items}.",
        "undo": "ಸರಿ, ಕೊನೆಯ ಎಂಟ್ರಿಯನ್ನು ರದ್ದುಗೊಳಿಸಿದ್ದೇನೆ.",
        "empty_undo": "ರದ್ದುಗೊಳಿಸಲು ಏನೂ ಇಲ್ಲ.",
        "clarify": "ಒಂದಕ್ಕಿಂತ ಹೆಚ್ಚು ಹೆಸರುಗಳಿವೆ: {names}. ದಯವಿಟ್ಟು ಪೂರ್ಣ ಹೆಸರು ಹೇಳಿ.",
        "fallback": "ಕ್ಷಮಿಸಿ, ಸರಿಯಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ. ರಮೇಶ್ ಖಾತೆಗೆ 145 ರೂಪಾಯಿ ಸೇರಿಸಿ ಎಂದು ಹೇಳಿ."
    },
    "mr-IN": {
        "credit": "ठीक आहे! {name} यांच्या खात्यात {amt} रुपये लिहिले आहेत. आता एकूण बाकी {bal} रुपये आहे.",
        "payment": "धन्यवाद! {name} कडून {amt} रुपये रोख जमा केले आहेत. आता बाकी {bal} रुपये आहे.",
        "balance": "{name} यांची एकूण बाकी {bal} रुपये आहे.",
        "reorder_add": "{item} ऑर्डर लिस्टमध्ये जोडले आहे.",
        "reorder_read": "आजच्या ऑर्डर लिस्टमध्ये हे सामान आहे: {items}.",
        "undo": "ठीक आहे, शेवटची नोंद रद्द केली आहे.",
        "empty_undo": "रद्द करण्यासाठी काहीही नाही.",
        "clarify": "एकापेक्षा जास्त नावे सापडली आहेत: {names}. कृपया पूर्ण नाव सांगा.",
        "fallback": "माफ करा, नीट समजले नाही. रमेश खात्यात 145 रुपये लिहा असे सांगा."
    }
}

LOCAL_ALIASES = {
    "ramesh": "Ramesh Sharma", "రమేష్": "Ramesh Sharma", "रमेश": "Ramesh Sharma", "ரமேஷ்": "Ramesh Sharma", "ರಮೇಶ್": "Ramesh Sharma",
    "suresh": "Suresh Patel", "సురేష్": "Suresh Patel", "सुरेश": "Suresh Patel", "சுரேஷ்": "Suresh Patel", "ಸುರೇಶ್": "Suresh Patel",
    "anita": "Anita Verma", "అనిత": "Anita Verma", "अनीता": "Anita Verma", "அனிதா": "Anita Verma", "ಅನಿತಾ": "Anita Verma",
    "mohan": "Mohan Rao", "మోహన్": "Mohan Rao", "मोहन": "Mohan Rao", "மோகன்": "Mohan Rao", "ಮೋಹನ್": "Mohan Rao",
    "deepak": "Deepak Yadav", "దీపక్": "Deepak Yadav", "दीपक": "Deepak Yadav", "தீபக்": "Deepak Yadav", "ದೀಪಕ್": "Deepak Yadav",
}

class VoiceCommand(BaseModel):
    transcript: str
    lang: str = "en-IN"

def find_customer(text: str):
    t_lower = text.lower()
    found = set()
    for alias, full_name in LOCAL_ALIASES.items():
        if alias in t_lower:
            found.add(full_name)
    return list(found)

def disp_name(cust: str, lang: str):
    return LOCAL_NAMES.get(cust, {}).get(lang, cust)

@app.get("/", response_class=HTMLResponse)
def serve_ui():
    return Path("index.html").read_text(encoding="utf-8")

@app.get("/api/tts")
def tts_audio(text: str, lang: str = "te-IN"):
    tl = lang.split("-")[0]
    q = urllib.parse.quote(text[:200])
    url = f"https://translate.googleapis.com/translate_tts?ie=UTF-8&client=tw-ob&tl={tl}&q={q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return Response(content=resp.read(), media_type="audio/mpeg")
    except Exception:
        return Response(status_code=204)

@app.get("/api/state")
def get_state():
    return {
        "customers": customers,
        "reorder_list": reorder_list,
        "whatsapp_logs": whatsapp_logs[-5:][::-1],
    }

@app.post("/api/command")
def process_command(cmd: VoiceCommand):
    raw = cmd.transcript.strip()
    text = raw.lower()
    t = TEMPLATES.get(cmd.lang, TEMPLATES["en-IN"])
    responses = []

    if any(k in text for k in ["cancel last", "undo", "రద్దు", "हटा", "रद्द", "நீக்கு"]):
        if not undo_stack:
            return {"spoken": t["empty_undo"], "status": "warn", **get_state()}
        last = undo_stack.pop()
        if last["type"] == "credit":
            customers[last["customer"]]["balance"] -= last["amount"]
            customers[last["customer"]]["history"].pop()
        elif last["type"] == "payment":
            customers[last["customer"]]["balance"] += last["amount"]
            customers[last["customer"]]["history"].pop()
        elif last["type"] == "reorder" and last["item"] in reorder_list:
            reorder_list.remove(last["item"])
        return {"spoken": t["undo"].format(desc=last["desc"]), "status": "ok", **get_state()}

    if any(k in text for k in ["read", "show", "what", "చదువు", "लिस्ट", "பட்டியல்", "ಪಟ್ಟಿ"]) and any(k in text for k in ["reorder", "order", "లిస్ట్", "लिस्ट", "பட்டியல்", "ಪಟ್ಟಿ"]):
        items_str = ", ".join(reorder_list) if reorder_list else "none"
        return {"spoken": t["reorder_read"].format(items=items_str), "status": "ok", **get_state()}

    reorder_match = re.search(r"add\s+([^.?!]+?)\s+to\s+(?:my\s+)?reorder\s+list", text)
    if reorder_match:
        item_name = reorder_match.group(1).strip().title()
        if item_name not in reorder_list:
            reorder_list.append(item_name)
            undo_stack.append({"type": "reorder", "item": item_name, "desc": f"Added {item_name}"})
        responses.append(t["reorder_add"].format(item=item_name))

    if any(k in text for k in ["how much", "balance", "owe", "kitna", "బాకీ", "ఎంత", "बाकी", "பாக்கி", "ಬಾಕಿ"]):
        matches = find_customer(raw)
        if len(matches) == 1:
            c = matches[0]
            return {"spoken": t["balance"].format(name=disp_name(c, cmd.lang), bal=customers[c]["balance"]), "status": "ok", **get_state()}
        elif len(matches) > 1:
            return {"spoken": t["clarify"].format(names=" or ".join(matches)), "status": "warn", **get_state()}

    amt_match = re.search(r"(\d+)", text)
    matches = find_customer(raw)

    if amt_match and matches:
        if len(matches) > 1:
            return {"spoken": t["clarify"].format(names=" or ".join(matches)), "status": "warn", **get_state()}
        cust = matches[0]
        cname = disp_name(cust, cmd.lang)
        amount = int(amt_match.group(1))
        note_match = re.search(r"for\s+([^.?!]+)", text)
        note = note_match.group(1).strip() if note_match else "groceries"

        if any(k in text for k in ["gave", "paid", "jama", "de diye", "received", "ఇచ్చాడు", "జమ", "दिए", "जमा", "கொடுத்தார்", "ಕೊಟ್ಟರು"]):
            customers[cust]["balance"] = max(0, customers[cust]["balance"] - amount)
            customers[cust]["history"].append(f"-₹{amount} cash paid ({datetime.now().strftime('%I:%M %p')})")
            undo_stack.append({"type": "payment", "customer": cust, "amount": amount, "desc": f"₹{amount} from {cust}"})
            new_bal = customers[cust]["balance"]
            whatsapp_logs.append(f"WhatsApp to {cust}: Received ₹{amount}. Remaining balance: ₹{new_bal}.")
            responses.insert(0, t["payment"].format(amt=amount, name=cname, bal=new_bal))
        else:
            customers[cust]["balance"] += amount
            customers[cust]["history"].append(f"+₹{amount} ({note}) ({datetime.now().strftime('%I:%M %p')})")
            undo_stack.append({"type": "credit", "customer": cust, "amount": amount, "desc": f"₹{amount} to {cust}"})
            new_bal = customers[cust]["balance"]
            whatsapp_logs.append(f"WhatsApp to {cust}: Added ₹{amount} ({note}). Total due: ₹{new_bal}.")
            responses.insert(0, t["credit"].format(amt=amount, name=cname, bal=new_bal))

    if responses:
        return {"spoken": " ".join(responses), "status": "ok", **get_state()}

    return {"spoken": t["fallback"], "status": "warn", **get_state()}
