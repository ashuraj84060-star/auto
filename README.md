# Gmail Creator Outreach Agent

A free, local-first creator CRM and Gmail draft assistant.

## What works in this starter
- Dashboard with creator, email, draft and sent-status counts.
- Add creators and check a user-supplied public contact/profile page for visible email addresses.
- CSV import and export.
- SQLite creator database, campaign tracker and draft activity log.
- Personalized email drafting with local Ollama (`qwen2.5:3b`).
- A non-AI fallback email template if Ollama is offline.
- Gmail API OAuth connection and Gmail **draft creation only**. It never sends email automatically.

## Honest limitations
- It does not scrape every social platform or bypass logins, CAPTCHAs, rate limits or platform terms.
- Public email lookup checks only the URL supplied by you; it never guesses an address.
- Gmail drafts require a Google Cloud project, Gmail API enabled, and OAuth Desktop credentials. Google may require the OAuth app to be in testing mode with your Gmail address added as a test user. This is free for this personal use case, subject to Google's policies and quotas.
- No paid AI API or paid database is used. Ollama runs locally.
- The user must review drafts and send them manually. Follow applicable email laws and honor opt-outs.

## Windows setup (beginner-friendly)

### 1. Extract the ZIP
Extract `gmail_creator_outreach_agent.zip` to a folder, for example:
`C:\\Users\\YourName\\gmail_creator_outreach_agent`

### 2. Open Command Prompt in that folder
In File Explorer, open the extracted folder, click the address bar, type `cmd`, and press Enter.

### 3. Create the Python environment
Run these commands one at a time:
```bat
python -m venv .venv
.venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. (Optional) Set up local AI
Install Ollama and run:
```bat
ollama pull qwen2.5:3b
```
If Ollama is unavailable, the app still creates a basic editable email template.

### 5. Set up Gmail OAuth
1. Open Google Cloud Console: https://console.cloud.google.com/
2. Create a project and enable **Gmail API**.
3. Configure OAuth consent screen. For personal testing, choose External and add your own Gmail address as a test user if required.
4. Create credentials: **OAuth client ID** → **Desktop app**.
5. Download the JSON file.
6. Rename it to `credentials.json` and place it beside `app.py`.

Do not upload `credentials.json` or `token.json` to GitHub.

### 6. Run the checks
```bat
python -m unittest discover -s tests -v
python -m py_compile app.py core.py
```

### 7. Start the app
```bat
streamlit run app.py
```
Open http://localhost:8501

### Gmail connection
In the app, go to Settings → Connect Gmail. A browser window opens for Google authorization. After approval, the app can create drafts in Gmail. Drafts are not sent automatically.

## Local data
`creator_outreach.db` stores creator and campaign records. `token.json` stores your local OAuth token. Both are excluded from Git.
