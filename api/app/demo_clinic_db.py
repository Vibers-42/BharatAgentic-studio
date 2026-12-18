"""Builds the demo clinic SQLite database: fictional patients, appointments and lab tests, with dates around
today so questions like "which appointments are tomorrow?" or "which lab tests are pending?" have answers.
Every name and number is made up."""

import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PATIENTS = [
    ("Ravi Kumar", "te"), ("Lakshmi Devi", "te"), ("Suresh Reddy", "te"), ("Anitha Rao", "te"),
    ("Priya Sharma", "hi"), ("Amit Verma", "hi"), ("Sunita Gupta", "hi"), ("Rahul Singh", "hi"),
    ("Meena Iyer", "en"), ("Joseph Thomas", "en"), ("Fatima Begum", "te"), ("Kiran Naidu", "te"),
]
DOCTORS = [("Dr. Padma Rao", "General Medicine", 400), ("Dr. Arjun Mehta", "Cardiology", 800),
           ("Dr. Sravani K", "Paediatrics", 500), ("Dr. Imran Khan", "Orthopaedics", 700)]
TESTS = [("Complete Blood Count", 350), ("Lipid Profile", 600), ("Thyroid Profile", 550),
         ("HbA1c", 450), ("Vitamin D", 1200), ("Liver Function Test", 700)]


def build(path: str | Path, today: date | None = None) -> Path:
    today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    rnd = random.Random(42)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE patients (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, preferred_language TEXT);
        CREATE TABLE appointments (
            id INTEGER PRIMARY KEY, patient_id INTEGER REFERENCES patients(id), doctor TEXT, department TEXT,
            scheduled_on TEXT, time_slot TEXT, status TEXT, fee_inr INTEGER);
        CREATE TABLE lab_tests (
            id INTEGER PRIMARY KEY, patient_id INTEGER REFERENCES patients(id), test_name TEXT, price_inr INTEGER,
            ordered_on TEXT, sample_collected INTEGER, status TEXT);
    """)
    for i, (name, lang) in enumerate(PATIENTS, 1):
        conn.execute("INSERT INTO patients VALUES (?, ?, ?, ?)", (i, name, f"98480{10000 + i * 137:05d}", lang))
    slots = ["09:30", "10:00", "10:30", "11:30", "12:00", "16:00", "16:30", "17:00"]
    aid = 0
    for offset in range(-6, 8):
        for _ in range(2 if offset else 3):
            aid += 1
            doctor, dept, fee = rnd.choice(DOCTORS)
            day = today + timedelta(days=offset)
            status = (rnd.choice(["completed", "completed", "no-show", "cancelled"]) if offset < 0
                      else "scheduled" if offset > 0 else rnd.choice(["scheduled", "checked-in"]))
            conn.execute("INSERT INTO appointments VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (aid, rnd.randint(1, len(PATIENTS)), doctor, dept, day.isoformat(), rnd.choice(slots), status, fee))
    for tid in range(1, 19):
        test, price = rnd.choice(TESTS)
        ordered = today - timedelta(days=rnd.randint(0, 9))
        collected = rnd.random() < 0.7
        status = ("report ready" if collected and rnd.random() < 0.6 else "processing") if collected else (
            rnd.choice(["sample pending", "cancelled"]))
        conn.execute("INSERT INTO lab_tests VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (tid, rnd.randint(1, len(PATIENTS)), test, price, ordered.isoformat(), int(collected), status))
    conn.commit()
    conn.close()
    return path
