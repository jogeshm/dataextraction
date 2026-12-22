# Document Extractor 

This app turns messy text into clean, organized information.

You can paste an invoice, email, or job post, even if the wording is incomplete or poorly formatted. The app finds the important details, such as names, dates, amounts, and contact information, and shows them in a structured form that is easy to read or reuse.

Anyone can use this pipeline to automate data extraction instead of copying details by hand.

## Architecture

```mermaid
flowchart LR
    A["Unstructured Input<br/>(Invoice / Email / Job Post)"] --> B["Agent / LLM Extraction<br/>(FastAPI + Gemini)"]
    B --> C{"Schema Validation<br/>(Pydantic / Types)"}
    C -- "Invalid / Parse Error" --> D["Retry / Fallback<br/>(Re-prompt or Flag Null)"]
    D --> C
    C -- "Valid" --> E["Structured JSON Output<br/>(document_type, data, missing_fields)"]
```

## Demo

![Document Extractor Demo](assets/demo.gif)

## What it can extract

- **Invoices**: vendor, customer, invoice number, dates, tax, and total
- **Emails**: sender, recipients, subject, date, summary, and action items
- **Job posts**: title, company, location, salary, skills, deadline, and contact email

If a detail is not actually in the text, the app leaves it blank instead of guessing.

## How to use it

1. Install Python, then install the project packages:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Copy `.env.example` to `.env` and add your Gemini API key.

3. Start the extraction service:

```powershell
python -m uvicorn main:app --reload
```

4. In a second terminal, start the demo screen (if asked for an email, leave it blank and press **Enter**):

```powershell
python -m streamlit run app.py
```

5. Open the Streamlit page, paste your text, choose a document type or leave it on **auto**, and click **Extract**.

You can also send text to the service directly if you want to connect it to another tool or workflow.

## Output

After you click **Extract**, the app shows three parts:

1. **Document type**: invoice, email, or job post
2. **Extracted data**: the details found in the text
3. **Missing fields**: items that were not present, shown as blank (`null`)

Example output shape:

```json
{
  "document_type": "invoice",
  "data": {
    "vendor_name": "Acme Supplies Pvt Ltd",
    "invoice_number": "INV-2048"
  },
  "missing_fields": ["due_date"]
}
```

That structured output is what you can save, review, or send to another tool.

## Examples

Full sample texts are in [examples/sample_inputs.md](examples/sample_inputs.md). The notes below only highlight each case.

### 1. Complete invoice

**Input highlight:** a clean tax invoice with vendor, dates, tax, and total.

**Output:**

```json
{
  "document_type": "invoice",
  "data": {
    "vendor_name": "Acme Supplies Pvt Ltd",
    "customer_name": "Northwind Traders",
    "invoice_number": "INV-2048",
    "invoice_date": "2026-11-03",
    "due_date": "2026-11-17",
    "total_amount": { "amount": "6112.4", "currency": "INR" },
    "tax_amount": "932.4"
  },
  "missing_fields": []
}
```

### 2. Truncated invoice

**Input highlight:** `Invoice from Blue Oak LLC ... Amount due: USD 1840.00 --- page cut off ---`

**Output:**

```json
{
  "document_type": "invoice",
  "data": {
    "vendor_name": "Blue Oak LLC",
    "customer_name": "Harbor & Co",
    "invoice_number": "BO-991",
    "invoice_date": "2026-01-12",
    "due_date": null,
    "total_amount": { "amount": "1840.0", "currency": "USD" },
    "tax_amount": null
  },
  "missing_fields": ["due_date", "tax_amount"]
}
```

### 3. Messy invoice

**Input highlight:** `Dt: 03/11/2026` and `TOTAL PAYABLE: Rs. 7,375/-`

**Output:**

```json
{
  "document_type": "invoice",
  "data": {
    "vendor_name": "Riverstone Cafe",
    "customer_name": "Maya Iyer",
    "invoice_number": "RC/77-A",
    "invoice_date": "2026-11-03",
    "due_date": null,
    "total_amount": { "amount": "7375", "currency": "INR" },
    "tax_amount": "1125"
  },
  "missing_fields": ["due_date"]
}
```

### 4. Informal email

**Input highlight:** a short email with no sent date and no action items.

**Output:**

```json
{
  "document_type": "email",
  "data": {
    "sender_name": "Leo Martinez",
    "sender_email": "leo.martinez@harbor.example",
    "recipient_names": ["Maya Iyer"],
    "subject": "Cafe menu proofs",
    "date_sent": null,
    "action_items": null,
    "summary": "Leo Martinez sent the revised menu proofs to Maya Iyer."
  },
  "missing_fields": ["date_sent", "action_items"]
}
```

### 5. Incomplete job post

**Input highlight:** `We're hiring! ... Salary not listed. No closing date given.`

**Output:**

```json
{
  "document_type": "job_post",
  "data": {
    "job_title": "Data Analyst",
    "company_name": "Northwind Traders",
    "location": "Remote",
    "salary_range": null,
    "required_skills": ["SQL", "Excel", "Python"],
    "application_deadline": null,
    "contact_email": "careers@northwind.example"
  },
  "missing_fields": ["salary_range", "application_deadline"]
}
```

