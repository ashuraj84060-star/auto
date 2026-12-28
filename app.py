import csv
import io
import re
import sqlite3
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup

from core import (
    init_db, add_creator, list_creators, update_creator_status,
    add_campaign, list_campaigns, log_draft, list_drafts,
    extract_public_emails, generate_email, gmail_status,
    connect_gmail, create_gmail_draft, disconnect_gmail, valid_email,
)

APP_DIR = Path(__file__).parent
st.set_page_config(page_title="Creator Outreach Agent", page_icon="✉️", layout="wide")
init_db()

st.markdown("""
<style>
.block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
[data-testid="stMetric"] {background: rgba(128,128,128,.07); padding: 14px; border-radius: 12px;}
.small-muted {color: #777; font-size: .9rem;}
</style>
""", unsafe_allow_html=True)

with st.sidebar:
    st.title("✉️ Creator Outreach")
    st.caption("Local AI • Gmail drafts • Creator CRM")
    page = st.radio("Navigation", [
        "Dashboard", "Find / Add Creators", "Creator Database",
        "AI Email Writer", "Campaigns", "Settings"
    ])
    st.divider()
    if gmail_status():
        st.success("Gmail connected")
    else:
        st.warning("Gmail not connected")
    st.caption("₹0 software/API budget. Google OAuth setup is required.")

creators = list_creators()
campaigns = list_campaigns()
drafts = list_drafts()

if page == "Dashboard":
    st.title("Dashboard")
    st.caption("Your creator outreach workspace")
    total = len(creators)
    with_email = sum(1 for c in creators if c["email"])
    draft_count = len(drafts)
    sent_count = sum(1 for c in creators if c["status"] == "Sent")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total creators", total)
    m2.metric("Public emails", with_email)
    m3.metric("Drafts created", draft_count)
    m4.metric("Marked sent", sent_count)
    st.subheader("Recent creators")
    if creators:
        st.dataframe(pd.DataFrame(creators).head(8), use_container_width=True, hide_index=True)
    else:
        st.info("Abhi creator database khaali hai. Find / Add Creators se pehla creator add karein.")
    st.subheader("Recent email drafts")
    if drafts:
        st.dataframe(pd.DataFrame(drafts).head(8), use_container_width=True, hide_index=True)
    else:
        st.caption("Abhi koi Gmail draft log nahi hua.")

elif page == "Find / Add Creators":
    st.title("Find / Add Creators")
    st.info("Starter version sirf aapke diye hue public profile/contact URL ko check karta hai. Yeh platform restrictions bypass karke sabhi creators ko automatically scrape nahi karta.")
    with st.form("creator_add_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        name = c1.text_input("Creator / channel name *")
        platform = c2.selectbox("Platform", ["YouTube", "Instagram", "TikTok", "Facebook", "X", "Twitch", "Blog / Website", "Other"])
        url = st.text_input("Public profile or contact-page URL *", placeholder="https://example.com/contact")
        niche = st.text_input("Niche", placeholder="Tech, fitness, beauty...")
        notes = st.text_area("Research notes")
        submitted = st.form_submit_button("Check page and save creator", type="primary")
    if submitted:
        if not name.strip() or not url.strip():
            st.error("Creator name aur URL dono required hain.")
        else:
            try:
                found = extract_public_emails(url.strip())
                chosen = found[0] if len(found) == 1 else ""
                creator_id = add_creator(name.strip(), platform, url.strip(), chosen, niche.strip(), notes.strip())
                st.success(f"Creator saved. Public emails found: {len(found)}")
                if found:
                    st.write("Email candidates:")
                    for email in found:
                        st.code(email)
                    st.warning("Agar multiple emails mile hain, Creator Database mein jaakar correct business email update karein.")
                else:
                    st.info("Email nahi mila. Creator ke official contact page ko manually check karein; address guess nahi kiya gaya.")
            except Exception as exc:
                st.error(f"Page check failed: {exc}")
                st.caption("URL publicly accessible hona chahiye. Login/CAPTCHA ya blocked pages supported nahi hain.")

    st.divider()
    st.subheader("Import creators from CSV")
    st.write("Required column: `name`. Optional columns: `platform`, `profile_url`, `email`, `niche`, `notes`.")
    upload = st.file_uploader("Choose CSV file", type=["csv"])
    if upload and st.button("Import CSV"):
        try:
            frame = pd.read_csv(upload).fillna("")
            if "name" not in frame.columns:
                st.error("CSV mein `name` column required hai.")
            else:
                added, skipped = 0, 0
                for _, row in frame.iterrows():
                    email = str(row.get("email", "")).strip()
                    if email and not valid_email(email):
                        email = ""
                    try:
                        add_creator(
                            str(row.get("name", "")).strip(),
                            str(row.get("platform", "Other")).strip() or "Other",
                            str(row.get("profile_url", "")).strip(),
                            email,
                            str(row.get("niche", "")).strip(),
                            str(row.get("notes", "")).strip(),
                        )
                        added += 1
                    except Exception:
                        skipped += 1
                st.success(f"Import complete: {added} added, {skipped} skipped.")
        except Exception as exc:
            st.error(f"CSV import error: {exc}")

elif page == "Creator Database":
    st.title("Creator Database")
    if not creators:
        st.info("No creators saved yet.")
    else:
        frame = pd.DataFrame(creators)
        search = st.text_input("Search by name, email, niche or platform")
        if search:
            mask = frame.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
            frame = frame[mask]
        st.dataframe(frame, use_container_width=True, hide_index=True)
        csv_bytes = frame.to_csv(index=False).encode("utf-8")
        st.download_button("Download filtered CSV", csv_bytes, "creators.csv", "text/csv")
        st.divider()
        st.subheader("Update creator")
        options = {f'{c["name"]} — {c["platform"]} (ID {c["id"]})': c for c in creators}
        chosen_label = st.selectbox("Select creator", list(options))
        chosen = options[chosen_label]
        with st.form("edit_creator"):
            email = st.text_input("Business email", value=chosen["email"] or "")
            status = st.selectbox("Outreach status", ["New", "Draft created", "Sent", "Replied", "Do not contact"],
                                  index=["New", "Draft created", "Sent", "Replied", "Do not contact"].index(chosen["status"]))
            save = st.form_submit_button("Save changes")
        if save:
            if email.strip() and not valid_email(email.strip()):
                st.error("Email format valid nahi lag raha.")
            else:
                update_creator_status(chosen["id"], email.strip(), status)
                st.success("Creator updated. Page refresh karein to latest data dikhega.")

elif page == "AI Email Writer":
    st.title("AI Email Writer")
    eligible = [c for c in creators if c["email"] and c["status"] != "Do not contact"]
    if not eligible:
        st.warning("Email wale creator add karein ya Creator Database mein business email update karein.")
    else:
        labels = {f'{c["name"]} — {c["email"]}': c for c in eligible}
        label = st.selectbox("Choose creator", list(labels))
        creator = labels[label]
        with st.form("email_writer"):
            brand = st.text_area("Your startup / brand details *", placeholder="We are a startup helping...")
            offer = st.text_area("Collaboration proposal *", placeholder="Paid collaboration, product review, affiliate...")
            tone = st.selectbox("Tone", ["Friendly and professional", "Short and direct", "Warm and conversational"])
            campaign_name = st.text_input("Campaign name", value="Creator outreach")
            generate = st.form_submit_button("Generate email", type="primary")
        if generate:
            if not brand.strip() or not offer.strip():
                st.error("Brand details aur collaboration proposal fill karein.")
            else:
                try:
                    result = generate_email(creator, brand, offer, tone)
                    st.session_state["email_result"] = result
                    st.session_state["email_creator_id"] = creator["id"]
                    st.session_state["email_creator"] = creator
                    st.session_state["email_campaign_name"] = campaign_name.strip() or "Creator outreach"
                except Exception as exc:
                    st.error(f"Email generation failed: {exc}")
        if st.session_state.get("email_result") and st.session_state.get("email_creator_id") == creator["id"]:
            with st.form("draft_review"):
                subject = st.text_input("Subject", value=st.session_state["email_result"]["subject"])
                body = st.text_area("Review and edit email", value=st.session_state["email_result"]["body"], height=280)
                create = st.form_submit_button("Create Gmail draft", type="primary")
            if create:
                if not gmail_status():
                    st.error("Pehle Settings page se Gmail connect karein.")
                elif not subject.strip() or not body.strip():
                    st.error("Subject aur body khaali nahi ho sakte.")
                else:
                    try:
                        gmail_id = create_gmail_draft(creator["email"], subject.strip(), body.strip())
                        campaign_id = add_campaign(st.session_state["email_campaign_name"], brand, offer)
                        log_draft(creator["id"], campaign_id, creator["email"], subject.strip(), gmail_id)
                        update_creator_status(creator["id"], creator["email"], "Draft created")
                        st.success("Gmail draft created successfully. Gmail mein Drafts folder kholkar review karein.")
                        st.link_button("Open Gmail", "https://mail.google.com/mail/u/0/#drafts")
                    except Exception as exc:
                        st.error(f"Gmail draft create nahi hua: {exc}")
                        st.caption("Settings mein Gmail connection aur Google OAuth permissions check karein.")

elif page == "Campaigns":
    st.title("Campaigns")
    with st.form("campaign_create"):
        campaign_name = st.text_input("Campaign name")
        description = st.text_area("Campaign goal / offer")
        create_campaign = st.form_submit_button("Create campaign")
    if create_campaign:
        if campaign_name.strip():
            add_campaign(campaign_name.strip(), description, "")
            st.success("Campaign created.")
        else:
            st.error("Campaign name required hai.")
    st.subheader("Saved campaigns")
    campaigns = list_campaigns()
    if campaigns:
        st.dataframe(pd.DataFrame(campaigns), use_container_width=True, hide_index=True)
    else:
        st.caption("No campaigns yet.")
    st.subheader("Draft activity")
    drafts = list_drafts()
    if drafts:
        st.dataframe(pd.DataFrame(drafts), use_container_width=True, hide_index=True)
    else:
        st.caption("No drafts yet.")

elif page == "Settings":
    st.title("Settings")
    st.subheader("Gmail connection")
    st.write("Gmail API OAuth is used to create drafts in your own Gmail account. The app does not send messages.")
    st.write("1. Google Cloud Console mein project banayein (free). 2. Gmail API enable karein. 3. OAuth Client ID (Desktop app) banakar JSON download karein. 4. File ko is app folder mein `credentials.json` naam se rakhein.")
    credential_file = APP_DIR / "credentials.json"
    if credential_file.exists():
        st.success("credentials.json found.")
        if st.button("Connect Gmail", type="primary"):
            try:
                connect_gmail(str(credential_file))
                st.success("Gmail connected.")
                st.rerun()
            except Exception as exc:
                st.error(f"Gmail connection failed: {exc}")
    else:
        st.warning("credentials.json not found. Gmail connect karne se pehle setup complete karein.")
        st.code(str(credential_file))
    if gmail_status():
        st.success("Gmail is connected.")
        if st.button("Disconnect Gmail"):
            disconnect_gmail()
            st.success("Local Gmail token removed.")
            st.rerun()
    st.divider()
    st.subheader("Local AI (Ollama)")
    st.write("Model: `qwen2.5:3b`")
    st.write("Ollama must be running at `http://localhost:11434`. If unavailable, the app uses a safe basic template instead.")
    if st.button("Test Ollama"):
        try:
            r = requests.get("http://localhost:11434/api/tags", timeout=5)
            r.raise_for_status()
            names = [m.get("name") for m in r.json().get("models", [])]
            st.success("Ollama connected. Installed models: " + (", ".join(names) if names else "none"))
        except Exception as exc:
            st.error(f"Ollama not reachable: {exc}")
    st.divider()
    st.subheader("Data and privacy")
    st.write("Creators, campaign records and local OAuth token are stored on this computer. Never upload credentials.json or token files to GitHub.")
    st.caption("This app intentionally creates Gmail drafts only. You review and send them manually.")
