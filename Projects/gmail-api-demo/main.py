import base64
import os.path
from email.utils import parseaddr

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
MAX_RESULTS = 50                    
SENDER_FILTER = "info@grow.com.np"    

# True = show mails with this subject, False = hide them
SUBJECT_SWITCHES = {
    "Activate your GROW student portal account": True,
    "Enrollment Received": False,
    "Enrollment Update": False,
}


def authenticate_gmail():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as f:
            f.write(creds.to_json())
    return creds


def build_query():
    parts = [f"from:{SENDER_FILTER}"] if SENDER_FILTER else []
    subjects = [f'subject:"{s}"' for s, on in SUBJECT_SWITCHES.items() if on]
    if subjects:
        parts.append("(" + " OR ".join(subjects) + ")")
    return " ".join(parts)


def get_body(part):
    """First text/plain part found in the message."""
    data = part.get("body", {}).get("data")
    if part["mimeType"] == "text/plain" and data:
        return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace").strip()
    for sub in part.get("parts", []):
        body = get_body(sub)
        if body:
            return body
    return ""


def main():
    service = build("gmail", "v1", credentials=authenticate_gmail())
    print("Successfully connected to Gmail!\n")

    # Filtering happens on Gmail's side; results come newest first
    ids = service.users().messages().list(
        userId="me", labelIds=["INBOX"], q=build_query(), maxResults=MAX_RESULTS
    ).execute().get("messages", [])

    if not ids:
        print("No matching emails found.")
        return
    print(f"Found {len(ids)} email(s).\n")

    for i, m in enumerate(ids, start=1):
        mail = service.users().messages().get(userId="me", id=m["id"], format="full").execute()
        h = {x["name"].lower(): x["value"] for x in mail["payload"]["headers"]}
        name, addr = parseaddr(h.get("from", ""))

        print(f"EMAIL NUMBER: {i}")
        print(f"Email ID: {m['id']}")
        print(f"Subject: {h.get('subject', 'Not available')}")
        print(f"From: {name} ({addr})" if name else f"From: {addr}")
        print(f"Date: {h.get('date', 'Not available')}")
        print("Recipients:")
        print(f"* To: {h.get('to', 'Not available')}")
        print(f"* Cc: {h.get('cc', 'Not available')}")
        print(f"* Bcc: {h.get('bcc', 'Not available')}")
        print(f"\nEMAIL BODY\n{get_body(mail['payload']) or 'Not available'}")
        print("\n" + "=" * 50 + "\n")


if __name__ == "__main__":
    main()