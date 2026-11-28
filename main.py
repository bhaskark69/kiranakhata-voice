from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import re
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

reorder_list = ["Toor Dal (5kg)", "Sunflower Oil (1L pouches)", "Amul Butter", "Surf Excel"]
undo_stack = []
whatsapp_logs = []

class VoiceCommand(BaseModel):
    transcript: str

def find_customer(text: str):
    t_lower = text.lower()
    matches = [name for name in customers if name.lower() in t_lower]
    if matches:
        return matches
    words = re.findall(r"[a-zA-Z]+", t_lower)
    return [name for name in customers if any(w == name.split()[0].lower() for w in words)]

@app.get("/", response_class=HTMLResponse)
def serve_ui():
    return Path("index.html").read_text(encoding="utf-8")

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
    responses = []

    if "cancel last" in text or "undo" in text:
        if not undo_stack:
            return {"spoken": "Nothing to undo.", "status": "warn", **get_state()}
        last = undo_stack.pop()
        if last["type"] == "credit":
            customers[last["customer"]]["balance"] -= last["amount"]
            customers[last["customer"]]["history"].pop()
        elif last["type"] == "payment":
            customers[last["customer"]]["balance"] += last["amount"]
            customers[last["customer"]]["history"].pop()
        elif last["type"] == "reorder" and last["item"] in reorder_list:
            reorder_list.remove(last["item"])
        return {"spoken": f"Cancelled last entry: {last['desc']}.", "status": "ok", **get_state()}

    if ("read" in text or "show" in text or "what" in text) and "reorder" in text:
        items_str = ", ".join(reorder_list) if reorder_list else "no items"
        return {"spoken": f"Today's reorder list has {items_str}.", "status": "ok", **get_state()}

    reorder_match = re.search(r"add\s+(.+?)\s+to\s+(?:my\s+)?reorder\s+list", text)
    if reorder_match:
        item_name = reorder_match.group(1).strip().title()
        if item_name not in reorder_list:
            reorder_list.append(item_name)
            undo_stack.append({"type": "reorder", "item": item_name, "desc": f"Added {item_name} to reorder"})
        responses.append(f"{item_name} added to reorder list.")

    if "how much" in text or "balance" in text or "kitna" in text:
        matches = find_customer(raw)
        if len(matches) == 1:
            c = matches[0]
            bal = customers[c]["balance"]
            return {"spoken": f"{c} owes {bal} rupees.", "status": "ok", **get_state()}
        elif len(matches) > 1:
            return {"spoken": f"Which one: {' or '.join(matches)}?", "status": "warn", **get_state()}

    amt_match = re.search(r"(\d+)\s*(?:rupees|rs|₹)?", text)
    matches = find_customer(raw)

    if amt_match and matches:
        if len(matches) > 1:
            return {"spoken": f"Multiple customers found: {' or '.join(matches)}. Please say the full name.", "status": "warn", **get_state()}
        cust = matches[0]
        amount = int(amt_match.group(1))
        note_match = re.search(r"for\s+(.+?)(?:\.|$|add\s+)", text)
        note = note_match.group(1).strip() if note_match else "groceries"

        if any(k in text for k in ["gave", "paid", "jama", "de diye", "received"]):
            customers[cust]["balance"] = max(0, customers[cust]["balance"] - amount)
            customers[cust]["history"].append(f"-₹{amount} cash paid ({datetime.now().strftime('%I:%M %p')})")
            undo_stack.append({"type": "payment", "customer": cust, "amount": amount, "desc": f"₹{amount} payment from {cust}"})
            new_bal = customers[cust]["balance"]
            whatsapp_logs.append(f"WhatsApp to {cust}: Received ₹{amount}. Remaining balance: ₹{new_bal}.")
            responses.insert(0, f"Deducted {amount} rupees from {cust}. Remaining balance is {new_bal} rupees.")
        else:
            customers[cust]["balance"] += amount
            customers[cust]["history"].append(f"+₹{amount} ({note}) ({datetime.now().strftime('%I:%M %p')})")
            undo_stack.append({"type": "credit", "customer": cust, "amount": amount, "desc": f"₹{amount} credit to {cust}"})
            new_bal = customers[cust]["balance"]
            whatsapp_logs.append(f"WhatsApp to {cust}: Added ₹{amount} ({note}). Total due: ₹{new_bal}.")
            responses.insert(0, f"Added {amount} rupees to {cust}. New balance is {new_bal} rupees.")

    if responses:
        return {"spoken": " ".join(responses), "status": "ok", **get_state()}

    return {
        "spoken": "Sorry, I didn't catch that. Try saying: Add 145 rupees to Ramesh Sharma's khata, or How much does Ramesh owe?",
        "status": "warn",
        **get_state(),
    }
