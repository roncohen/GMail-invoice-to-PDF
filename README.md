# Gmail to PDF - Simple Invoice Converter

Convert Gmail invoice emails to PDF files in one command.

## Quick Start

```bash
# Install dependencies
uv pip -r install requirements.txt
uv run playwright install chromium

# Run
python gmail_to_pdf.py <credentials_file> <gmail_query> [output_dir] [max_results]
```

## Examples

```bash
# Apple invoices
python gmail_to_pdf.py creds.json '"Your invoice from Apple"' apple_pdfs/

# All 2024 invoices
python gmail_to_pdf.py creds.json 'subject:invoice after:2024/01/01 before:2025/12/31' invoices_2024/

# Amazon invoices (limit to 50)
python gmail_to_pdf.py creds.json 'from:amazon.com subject:invoice' amazon_pdfs/ 50

# Last 30 days
python gmail_to_pdf.py creds.json 'subject:invoice newer_than:30d' recent_invoices/
```

## How It Works

1. Authenticates with Gmail API (opens browser on first run)
2. Searches for emails matching your query
3. Downloads email HTML content
4. Converts each email to PDF using Chromium
5. Saves PDFs named by date and subject

## Gmail Query Examples

### By Vendor

```bash
'"Your invoice from Apple"'
'from:auto-confirm@amazon.com subject:invoice'
'from:service@paypal.com subject:receipt'
'from:receipts@stripe.com'
```

### By Date

```bash
'subject:invoice after:2024/01/01 before:2024/12/31'  # Year 2024
'subject:invoice after:2024/11/01 before:2024/12/01'  # November 2024
'subject:invoice newer_than:30d'                       # Last 30 days
```

### By Properties

```bash
'subject:invoice has:attachment'           # With attachments
'subject:invoice has:attachment filename:pdf'  # With PDF attachments
'subject:invoice is:unread'                # Unread only
```

### Combined

```bash
'(from:apple.com OR from:amazon.com) subject:invoice after:2024/01/01'
'subject:invoice has:attachment after:2024/01/01 before:2024/12/31'
```

## First Time Setup

### 1. Get Google API Credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project
3. Enable **Gmail API**
4. Create **OAuth 2.0 Client ID** (Desktop application)
5. Download credentials JSON file

### 2. Run the script

On first run, a browser will open asking you to authorize the app. After authorization, a `token.json` file is created for future use.

## Parameters

- **credentials_file** (required) - Path to Google OAuth2 credentials JSON
- **gmail_query** (required) - Gmail search query (same syntax as Gmail search)
- **output_dir** (optional) - Directory for PDFs (default: `invoice_pdfs/`)
- **max_results** (optional) - Maximum emails to process (default: 100)

## Output

PDFs are named: `<date>_<subject>.pdf`

Examples:

- `25_September_2025_Your_invoice_from_Apple.pdf`
- `2024-11-01_Amazon_Order_Invoice.pdf`

## Tips

1. **Test your query first** in Gmail web interface
2. **Start small** - use `max_results` to test with a few emails
3. **Check Gmail search syntax** - https://support.google.com/mail/answer/7190

## Troubleshooting

**"No module named google.auth"**

```bash
uv pip install google-auth google-auth-oauthlib google-api-python-client
```

**"Playwright not found"**

```bash
uv pip install playwright
uv run playwright install chromium
```

**"No messages found"**

- Test your query in Gmail web interface first
- Check query syntax (use quotes for exact phrases)

## Files

- **gmail_to_pdf.py** - Main script
- **token.json** - OAuth token (auto-created, don't commit to git)
- **credentials.json** - Your Google API credentials (keep secure)

## Security

- Scripts only request Gmail **read-only** permission
- All processing happens locally
- Keep `credentials.json` and `token.json` secure
- Don't commit credentials to version control
