# Tharun AI Chat

A ChatGPT-inspired personal AI web app built with Flask, SQLite, HTML, CSS and JavaScript.

## Included
- Email sign-up and login, password confirmation and arithmetic CAPTCHA
- Password hashing (PBKDF2)
- Chat interface with new chat and saved chat history
- Attach menu with camera, photos and file picker
- Browser speech-to-text voice input (Chrome/Edge support)
- Settings panel with a 1,000,000-token usage meter
- Responsive dark UI

## Run locally (Windows PowerShell)
1. Install Python 3.10 or newer.
2. Extract the ZIP and open the folder in VS Code.
3. Create a virtual environment:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
4. Install packages:
   ```powershell
   pip install -r requirements.txt
   ```
5. Copy `.env.example` to `.env`, then set a long random `FLASK_SECRET_KEY`.
6. Add your API key as `OPENAI_API_KEY` in `.env` to enable real AI replies.
7. Start:
   ```powershell
   python app.py
   ```
8. Open http://127.0.0.1:5000

Without an API key, the chat UI responds with setup guidance so you can test the interface.

## Important notes
- The one-million token figure is a per-account usage counter, not a free AI allowance. API usage may incur charges. Set billing and spending limits with your AI provider.
- API token counts are taken from provider usage when available. The no-key demo uses rough character-based estimates.
- Camera/photo/file selection is implemented, but files are not yet uploaded to an AI model. Image understanding, document extraction, and image generation require additional API routes and provider configuration.
- The CAPTCHA is a simple arithmetic check for a prototype, not production-grade bot protection.
- Before public deployment, add HTTPS, CSRF protection, rate limiting, secure cookie settings, password reset, email verification, upload validation/storage, and proper secret management.
- Never commit `.env`, API keys, or the SQLite database to GitHub.
- The `Images` and `Library` sidebar items are currently UI placeholders; the chat history is persisted in SQLite.
