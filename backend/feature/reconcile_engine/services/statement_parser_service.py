"""Bank statement parsing — pandas extracts exact cell text, an LLM normalizes
column/layout variation across different banks into a uniform schema.

A photo of a bankbook (存摺) or a printed statement is read by a vision model
instead, into the same schema, so review and matching don't care which it was."""

import base64
import io
import os
from datetime import date
from typing import Optional

import pandas as pd
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

from feature.reconcile_engine.models.statement_extraction import BankStatementExtraction
from util_services.llm_wrapper import invoke_llm_async, workflow_model


EXTRACTION_PROMPT_TEMPLATE = """
You are an expert financial data parser. Extract the statement metadata and all transaction
rows from the following raw CSV text, generated from a bank statement Excel file.

Rules for handling variations across different banks:
- Normalize all transaction dates to 'YYYY-MM-DD'.
- If a bank combines withdrawals and deposits into a single "Amount" column, place negative
  values in `withdrawal` (as a positive number) and positive values in `deposit`.
- Map varying column names to the target schema regardless of language, e.g. a column named
  "支出金額", "Withdrawal", or "Debit (MOP)" all map to `withdrawal`; "存入金額", "Deposit", or
  "Credit" all map to `deposit`.
- Infer the bank name and account number from any header/metadata rows if present, even if they
  appear above or interleaved with the transaction table.
- The statement period (e.g. "查詢記錄範圍", "Statement period", "From ... To ...") goes in
  `period_start` / `period_end` as 'YYYY-MM-DD'.
- Ignore blank rows, repeated table headers, and page-number rows.
- If a field cannot be determined, leave it null rather than guessing.

Raw CSV Input:
{csv_text}
"""


IMAGE_EXTRACTION_PROMPT = """
You are an expert financial data parser. The image is a photo of a bank passbook / bankbook
(存摺) page or a printed bank statement, taken with a phone. Extract the account metadata and
EVERY transaction row you can read.

Rules:
- Read the rows in order, top to bottom. One printed row = one transaction. Skip blank lines,
  headers, carried-forward / brought-forward lines (承上頁 / 過頁 / B/F / C/F) and page totals.
- Normalize dates to 'YYYY-MM-DD'. Today is {today}. Passbooks print short dates
  (26-10-02, 26/10/02, 02/10/26, 02OCT26): a two-digit year is 20YY. Choose the reading under
  which the dates run in order down the page and are not after today — e.g. "26-10-02" printed
  above "26-10-06" is 2026-10-02 (YY-MM-DD), not 2002-10-26.
- Money out (支出 / 提款 / 取款 / Withdrawal / Debit / DR) goes in `withdrawal`; money in
  (存入 / 存款 / Deposit / Credit / CR) goes in `deposit`, both as positive numbers. A single
  amount column with a sign or DR/CR marker is split the same way.
- `balance` is the running balance (結餘 / 餘額 / Balance) when printed.
- `type` is the transaction description / code as printed (轉賬, 支票存入, CHQ DEP, TFR, 現金 …).
- `counterparty_name`: the payer / payee name when one is printed anywhere on the row —
  including the remarks column (e.g. "陳XX", "宏XX建築工程有限公司"); masked characters stay as
  printed. Null when no name is printed (a cheque number or code is not a name).
- `remarks`: any other text on the row (cheque number, reference).
- Bank name and account number from the page header or cover if visible; masked digits stay
  masked. `period_start` / `period_end` = the first and last transaction dates on the page.
- Amounts: read every digit carefully; commas are thousands separators. If a value is
  unreadable, leave it null rather than guessing — a wrong amount is worse than a missing one.
"""

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
# Photos need a strong vision model (every digit matters); set STATEMENT_VISION_MODEL to change it.
DEFAULT_VISION_MODEL = "anthropic/claude-haiku-5.5"


def vision_model() -> str:
    load_dotenv()
    return os.getenv("STATEMENT_VISION_MODEL") or DEFAULT_VISION_MODEL


def is_image(filename: Optional[str]) -> bool:
    return (filename or "").lower().endswith(IMAGE_EXTENSIONS)


async def _parse_image(file_bytes: bytes, filename: str) -> BankStatementExtraction:
    ext = filename.lower().rsplit(".", 1)[-1]
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
    data_url = f"data:{mime};base64,{base64.b64encode(file_bytes).decode()}"
    prompt = IMAGE_EXTRACTION_PROMPT.replace("{today}", date.today().isoformat())
    message = HumanMessage(content=[
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
    ])
    return await invoke_llm_async(
        [message],
        BankStatementExtraction,
        llm_model=vision_model(),
        timeout=180,
    )


async def parse_bank_statement(file_bytes: bytes, filename: Optional[str] = None) -> BankStatementExtraction:
    """Parse an uploaded .xlsx/.xls bank statement, or a photo of a bankbook /
    statement (.jpg/.png/.webp), into structured transactions."""
    if is_image(filename):
        return await _parse_image(file_bytes, filename or "photo.jpg")
    df = pd.read_excel(io.BytesIO(file_bytes))
    csv_text = df.to_csv(index=False)

    prompt = EXTRACTION_PROMPT_TEMPLATE.format(csv_text=csv_text)

    return await invoke_llm_async(
        prompt,
        BankStatementExtraction,
        llm_model=workflow_model(),
    )
