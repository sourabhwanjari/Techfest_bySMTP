"""
Single backend configuration for the 6 registration forms.

The backend uses THIS config (and/or the Events sheet `fee_inr` column) as the
source of truth for team sizes, payable fees, and per-event extra questions.
Never trust an amount or fee sent from the browser!
"""

from typing import Any, Dict, List

EVENT_FORM_CONFIGS: Dict[str, Dict[str, Any]] = {
    "hackathon": {
        "event_id": "hackathon",
        "name": "Hackathon",
        "description": "24-hour style build sprint where teams ideate, prototype, and pitch real-world tech solutions.",
        "date": "12/3/2027",
        "time": "09:00 AM",
        "venue": "Library, 1st Floor, TGPCET, Nagpur",
        "min_size": 1,
        "max_size": 4,
        "fee_inr": 200,
        "rules": "Original idea and code built during the event. Max 4 members per team. Judges' decision is final.",
        "instructions": "Bring laptops, chargers, extension board, and college ID cards. Report 30 minutes early.",
        "registration_open": True,
        "extra_questions": [
            {
                "name": "track",
                "label": "Hackathon Track",
                "type": "select",
                "required": True,
                "options": [
                    "AI & Data Science",
                    "Web & Mobile Apps",
                    "Cybersecurity",
                    "Open Innovation",
                ],
            },
            {
                "name": "idea_title",
                "label": "Idea Title",
                "type": "text",
                "required": True,
                "placeholder": "e.g. Smart Campus Energy Monitor",
                "max_length": 120,
            },
            {
                "name": "short_idea",
                "label": "Short Idea Description",
                "type": "textarea",
                "required": True,
                "placeholder": "Explain the problem and your proposed solution in 2–4 sentences.",
                "max_length": 600,
            },
            {
                "name": "tech_stack",
                "label": "Planned Tech Stack",
                "type": "text",
                "required": True,
                "placeholder": "e.g. React, FastAPI, Python, Firebase",
                "max_length": 200,
            },
        ],
    },
    "code-sprint": {
        "event_id": "code-sprint",
        "name": "Code Sprint",
        "description": "Fast-paced competitive programming contest testing algorithms, data structures, and problem-solving speed.",
        "date": "12/3/2027",
        "time": "10:00 AM",
        "venue": "Library, 1st Floor, TGPCET, Nagpur",
        "min_size": 1,
        "max_size": 2,
        "fee_inr": 100,
        "rules": "No internet access during contest. Use C++, Java, or Python. Standard judge rules apply.",
        "instructions": "Report 20 minutes early with your college ID card. Bring your own water bottle.",
        "registration_open": True,
        "extra_questions": [
            {
                "name": "preferred_language",
                "label": "Preferred Programming Language",
                "type": "select",
                "required": True,
                "options": ["C++", "Java", "Python", "C"],
            },
            {
                "name": "coding_profile",
                "label": "Coding Profile URL (Optional)",
                "type": "text",
                "required": False,
                "placeholder": "GitHub / LeetCode / CodeChef link",
                "max_length": 200,
            },
        ],
    },
    "web-design": {
        "event_id": "web-design",
        "name": "Web Design",
        "description": "Design and build a responsive web interface around a surprise theme revealed at the start of the round.",
        "date": "12/3/2027",
        "time": "11:30 AM",
        "venue": "Library, 1st Floor, TGPCET, Nagpur",
        "min_size": 1,
        "max_size": 3,
        "fee_inr": 100,
        "rules": "HTML/CSS/JS or any frontend framework allowed. No pre-built complete templates.",
        "instructions": "Carry your laptop and charger. Submission link will be shared at the venue.",
        "registration_open": True,
        "extra_questions": [
            {
                "name": "design_stack",
                "label": "Frontend Stack You Will Use",
                "type": "select",
                "required": True,
                "options": ["HTML / CSS / JS", "React + Tailwind", "Bootstrap / Other", "Figma Prototype"],
            },
            {
                "name": "portfolio_url",
                "label": "Portfolio / GitHub Link (Optional)",
                "type": "text",
                "required": False,
                "placeholder": "https://...",
                "max_length": 200,
            },
        ],
    },
    "tech-quiz": {
        "event_id": "tech-quiz",
        "name": "Tech Quiz",
        "description": "Multi-round quiz covering computer science fundamentals, AI, gadgets, startups, and tech history.",
        "date": "12/3/2027",
        "time": "02:00 PM",
        "venue": "Library, 1st Floor, TGPCET, Nagpur",
        "min_size": 2,
        "max_size": 2,
        "fee_inr": 0,  # Free event — skips payment step!
        "rules": "No phones or smartwatches on stage. Quizmaster's decision is final.",
        "instructions": "Prelims will be pen-and-paper. Bring a pen and arrive 15 minutes early.",
        "registration_open": True,
        "extra_questions": [
            {
                "name": "favorite_topic",
                "label": "Team's Strongest Topic",
                "type": "select",
                "required": True,
                "options": ["AI & Data Science", "Core CS & Coding", "Web & Cloud", "Startups & Gadgets"],
            },
        ],
    },
    "robo-race": {
        "event_id": "robo-race",
        "name": "Robo Race",
        "description": "Navigate your wired or wireless bot through obstacles, ramps, and tight turns in the fastest time.",
        "date": "12/3/2027",
        "time": "03:30 PM",
        "venue": "Library, 1st Floor, TGPCET, Nagpur",
        "min_size": 2,
        "max_size": 4,
        "fee_inr": 250,
        "rules": "Max bot dimensions 25cm x 25cm. Max voltage 12V. Track touch incurs a 5-second penalty.",
        "instructions": "Complete bot inspection at the registration desk 30 minutes before your slot.",
        "registration_open": True,
        "extra_questions": [
            {
                "name": "bot_type",
                "label": "Bot Control Type",
                "type": "select",
                "required": True,
                "options": ["Wired", "Wireless (Bluetooth / RF)"],
            },
            {
                "name": "bot_dimensions",
                "label": "Bot Dimensions & Voltage",
                "type": "text",
                "required": True,
                "placeholder": "e.g. 20cm x 20cm, 12V battery",
                "max_length": 120,
            },
        ],
    },
    "ideathon": {
        "event_id": "ideathon",
        "name": "Ideathon",
        "description": "Pitch a disruptive startup or social-impact concept to faculty and industry judges in 5 minutes.",
        "date": "12/3/2027",
        "time": "04:00 PM",
        "venue": "Library, 1st Floor, TGPCET, Nagpur",
        "min_size": 1,
        "max_size": 3,
        "fee_inr": 100,
        "rules": "Max 7 slides. 5 minutes pitch + 2 minutes Q&A. Original ideas only.",
        "instructions": "Bring your presentation on a USB drive and keep a backup on Google Drive.",
        "registration_open": True,
        "extra_questions": [
            {
                "name": "problem_domain",
                "label": "Problem Domain",
                "type": "select",
                "required": True,
                "options": ["EdTech", "HealthTech", "FinTech", "Smart Campus", "Sustainability"],
            },
            {
                "name": "pitch_summary",
                "label": "One-Paragraph Pitch Summary",
                "type": "textarea",
                "required": True,
                "placeholder": "Summarize who has the problem, your solution, and why it matters.",
                "max_length": 600,
            },
        ],
    },
}


def get_extra_questions(event_id: str) -> List[Dict[str, Any]]:
    """Return configured extra questions for an event slug."""
    cfg = EVENT_FORM_CONFIGS.get(event_id.strip())
    return list(cfg["extra_questions"]) if cfg else []


def get_default_fee(event_id: str) -> int:
    """Return default fee in INR for an event slug."""
    cfg = EVENT_FORM_CONFIGS.get(event_id.strip())
    return int(cfg["fee_inr"]) if cfg else 0


def validate_extra_answers(event_id: str, answers: Dict[str, Any]) -> Dict[str, str]:
    """
    Validate and sanitize event-specific extra answers on the backend.
    Raises ValueError with a clear message if a required field is missing/invalid.
    """
    questions = get_extra_questions(event_id)
    cleaned: Dict[str, str] = {}
    raw_answers = answers or {}

    for q in questions:
        key = q["name"]
        label = q["label"]
        required = bool(q.get("required", False))
        value = " ".join(str(raw_answers.get(key, "") or "").strip().split())

        if required and not value:
            raise ValueError(f"{label} is required.")

        if value:
            if q["type"] == "select" and q.get("options"):
                if value not in q["options"]:
                    raise ValueError(f"Invalid selection for {label}.")
            max_len = int(q.get("max_length", 500))
            if len(value) > max_len:
                raise ValueError(f"{label} must be under {max_len} characters.")
            cleaned[key] = value

    return cleaned
