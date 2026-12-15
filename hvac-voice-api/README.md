# Annuva Homes AI Receptionist API

Persistent FastAPI backend powering the Annuva Homes virtual front-desk chat & voice receptionist. Handles multi-turn property inquiries, multimodal customer image inspection, office-hours/after-hours routing, and live human advisor handoffs bridged directly through Gmail SMTP/IMAP and Server-Sent Events (SSE).

## Key Features

- **Multi-Provider AI Routing:** Automatic fallback chain across Google Gemini, Groq, and local Ollama for fast text responses and vision-based image inspection.
- **Live Human Advisor Handoff (`AI ↔ Human`):** Escalates viewing bookings and specialist requests during office hours to assigned advisors via Gmail, syncs email replies live into the widget via SSE, and returns control to AI on `#ai` or inactivity timeout.
- **After-Hours Automation:** Answers inquiries 24/7 while dispatching formatted after-hours logs (with uploaded image attachments) for morning follow-up.
- **Persistent State:** Stores sessions, transcripts, lead details, and message history in Neon PostgreSQL with automatic session resumption.
- **Media & Property Previews:** Accepts customer image uploads (`/app/uploads`) and attaches live property gallery previews.

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, HTTPX
- **AI / Vision:** Google Gemini API, Groq API, Ollama (`llama3.2` / `qwen3-vl`)
- **Database:** Neon PostgreSQL (`psycopg`)
- **Email & Realtime:** Gmail SMTP/IMAP poller, Server-Sent Events (SSE)
- **Deployment:** Docker / Render
