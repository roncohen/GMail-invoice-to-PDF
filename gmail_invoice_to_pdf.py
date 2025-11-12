#!/usr/bin/env python3
"""
Fetch invoice emails from Gmail and convert them to PDF
"""
import json
import base64
import sys
import os
import re
from pathlib import Path
from datetime import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from playwright.sync_api import sync_playwright

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_gmail_service(credentials_file):
    """Authenticate and return Gmail API service"""
    creds = None
    token_file = 'token.json'

    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)

        with open(token_file, 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)

def extract_pdf_attachments(service, msg):
    """Extract PDF attachments from message"""
    pdf_attachments = []

    def check_part(part):
        if part.get('filename') and part.get('filename', '').lower().endswith('.pdf'):
            attachment_id = part.get('body', {}).get('attachmentId')
            if attachment_id:
                pdf_attachments.append({
                    'filename': part['filename'],
                    'attachment_id': attachment_id
                })

        # Recursively check nested parts
        if 'parts' in part:
            for nested_part in part['parts']:
                check_part(nested_part)

    # Check payload
    payload = msg.get('payload', {})

    if 'parts' in payload:
        for part in payload['parts']:
            check_part(part)
    else:
        check_part(payload)

    return pdf_attachments

def extract_body(msg):
    """Extract body from message, preferring HTML"""
    html_body = None
    plain_body = None

    def extract_from_part(part):
        nonlocal html_body, plain_body

        if part.get('mimeType') == 'text/html' and 'data' in part.get('body', {}):
            data = part['body']['data']
            html_body = base64.urlsafe_b64decode(data).decode('utf-8')
        elif part.get('mimeType') == 'text/plain' and 'data' in part.get('body', {}):
            data = part['body']['data']
            plain_body = base64.urlsafe_b64decode(data).decode('utf-8')

        # Recursively check nested parts
        if 'parts' in part:
            for nested_part in part['parts']:
                extract_from_part(nested_part)

    # Check payload
    payload = msg.get('payload', {})

    if 'parts' in payload:
        for part in payload['parts']:
            extract_from_part(part)
    else:
        extract_from_part(payload)

    # Return HTML if available, otherwise plain text
    return html_body if html_body else plain_body

def extract_headers(msg):
    """Extract common headers"""
    headers = {}
    for header in msg.get('payload', {}).get('headers', []):
        name = header['name'].lower()
        if name in ['from', 'to', 'subject', 'date']:
            headers[name] = header['value']
    return headers

def clean_filename(text):
    """Clean text to make it suitable for a filename"""
    text = re.sub(r'[<>:"/\\|?*]', '_', text)
    text = ' '.join(text.split())
    return text[:100]

def extract_date_from_body(body):
    """Try to extract invoice date from body"""
    date_match = re.search(r'(\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})', body)
    if date_match:
        return date_match.group(1)
    return None

def parse_email_date(date_str):
    """Parse email date header and return YYYY-MM-DD format"""
    if not date_str:
        return 'unknown_date'

    try:
        # Email date format: "Mon, 2 Jan 2023 12:34:56 +0000" or similar
        # Parse using datetime
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(date_str)
        return dt.strftime('%Y-%m-%d')
    except Exception:
        # Fallback: try to extract year-month-day if possible
        try:
            # Look for year in the string
            year_match = re.search(r'20\d{2}', date_str)
            if year_match:
                return year_match.group(0)
            return 'unknown_date'
        except Exception:
            return 'unknown_date'

def create_invoice_html(subject, body):
    """Create a complete HTML document"""
    # Check if body already has HTML structure
    if '<html' in body.lower():
        return body
    elif '<div' in body or '<table' in body or '<style' in body:
        # Has HTML content but no wrapper
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{subject}</title>
</head>
<body>
{body}
</body>
</html>
"""
        return html
    else:
        # Plain text
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{subject}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif;
            margin: 40px;
            color: #333;
            line-height: 1.6;
        }}
    </style>
</head>
<body>
    <pre style="white-space: pre-wrap; font-family: inherit;">{body}</pre>
</body>
</html>
"""
        return html

def fetch_and_convert(query, credentials_file, output_dir, max_results=100):
    """Fetch emails matching query and convert to PDFs"""

    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    print(f"Authenticating with Gmail...")
    service = get_gmail_service(credentials_file)

    # Search for messages
    print(f"Searching for messages: {query}")
    results = service.users().messages().list(
        userId='me',
        q=query,
        maxResults=max_results
    ).execute()

    messages = results.get('messages', [])

    if not messages:
        print("No messages found!")
        return

    print(f"Found {len(messages)} messages")
    print(f"Converting to PDFs in {output_dir}...")

    converted = 0
    skipped = 0

    with sync_playwright() as p:
        browser = p.chromium.launch()

        for i, msg_ref in enumerate(messages, 1):
            try:
                print(f"Processing {i}/{len(messages)}...", end='\r')

                # Get full message
                msg = service.users().messages().get(
                    userId='me',
                    id=msg_ref['id'],
                    format='full'
                ).execute()

                # Extract data
                headers = extract_headers(msg)
                subject = headers.get('subject', 'No Subject')

                # Check for PDF attachments first
                pdf_attachments = extract_pdf_attachments(service, msg)

                # Parse date for filename - format as YYYY-MM-DD
                date_str = parse_email_date(headers.get('date', ''))

                if pdf_attachments:
                    # Use PDF attachments instead of converting body
                    for att in pdf_attachments:
                        try:
                            # Download attachment
                            attachment = service.users().messages().attachments().get(
                                userId='me',
                                messageId=msg_ref['id'],
                                id=att['attachment_id']
                            ).execute()

                            # Decode attachment data
                            file_data = base64.urlsafe_b64decode(attachment['data'])

                            # Create filename using original attachment name or subject
                            if att['filename']:
                                filename = f"{date_str}_{clean_filename(att['filename'])}"
                            else:
                                filename = f"{date_str}_{clean_filename(subject)}.pdf"

                            output_file = output_path / filename

                            # Write PDF file
                            with open(output_file, 'wb') as f:
                                f.write(file_data)

                            converted += 1

                        except Exception as e:
                            print(f"\nError downloading attachment: {e}")
                            continue
                else:
                    # No PDF attachments, fall back to body conversion
                    body = extract_body(msg)

                    # Skip if no body
                    if not body or len(body) < 100:
                        skipped += 1
                        continue

                    # Try to extract date from body
                    invoice_date = extract_date_from_body(body)

                    if invoice_date:
                        # Parse the invoice date from body if found
                        try:
                            dt = datetime.strptime(invoice_date, '%d %B %Y')
                            date_str = dt.strftime('%Y-%m-%d')
                        except Exception:
                            pass  # Keep the email header date

                    # Create filename
                    filename = f"{date_str}_{clean_filename(subject)}.pdf"
                    output_file = output_path / filename

                    # Create HTML and convert to PDF
                    html_content = create_invoice_html(subject, body)

                    page = browser.new_page()
                    page.set_content(html_content)
                    page.pdf(path=str(output_file), format='Letter')
                    page.close()

                    converted += 1

            except Exception as e:
                print(f"\nError processing message {i}: {e}")
                skipped += 1
                continue

        browser.close()

    print(f"\n\nCompleted!")
    print(f"  Converted: {converted} PDFs")
    print(f"  Skipped: {skipped} messages")
    print(f"  Output: {output_dir}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python gmail_to_pdf.py <credentials_file> <query> [output_dir] [max_results]")
        print()
        print("Examples:")
        print('  python gmail_to_pdf.py creds.json \'"Your invoice from Apple"\' apple_pdfs/')
        print('  python gmail_to_pdf.py creds.json \'subject:invoice after:2024/01/01\' invoices_2024/')
        print('  python gmail_to_pdf.py creds.json \'from:amazon.com subject:invoice\' amazon_pdfs/ 50')
        sys.exit(1)

    credentials_file = sys.argv[1]
    query = sys.argv[2]
    output_dir = sys.argv[3] if len(sys.argv) > 3 else 'invoice_pdfs'
    max_results = int(sys.argv[4]) if len(sys.argv) > 4 else 100

    fetch_and_convert(query, credentials_file, output_dir, max_results)
