"""
HTML Skeleton Generator

Generates clean, professional HTML quotation templates.
Based on the CHUNPAK Engineering Consultancy design system.
"""
from typing import Dict, List
from datetime import datetime


def generate_html_skeleton(
    fields: List[Dict],
    doc_type: str = "quotation",
    template_name: str = "",
    company_name_zh: str = "",
    company_name_en: str = "",
    company_location: str = "",
) -> str:
    """
    Generate a clean HTML form skeleton from template fields.
    
    Args:
        fields: List of field dictionaries (used for field mapping)
        doc_type: Document type (quotation, invoice, receipt)
        template_name: Optional template name
        company_name_zh: Chinese company name
        company_name_en: English company name
        company_location: Company location/industry tag
    
    Returns:
        Complete HTML document string
    """
    current_date = datetime.now().strftime("%Y-%m-%d")
    
    # Document type configurations
    doc_config = {
        "quotation": {
            "title_zh": "報價單",
            "title_en": "QUOTATION SHEET",
            "subtitle": "Official quotation",
            "number_prefix": "[INV/Q]",
        },
        "invoice": {
            "title_zh": "發票",
            "title_en": "INVOICE",
            "subtitle": "Official invoice",
            "number_prefix": "[INV]",
        },
        "receipt": {
            "title_zh": "收據",
            "title_en": "RECEIPT",
            "subtitle": "Official receipt",
            "number_prefix": "[RCP]",
        },
    }
    
    config = doc_config.get(doc_type, doc_config["quotation"])
    
    return f'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{config["title_en"]} — Document</title>

    <!-- Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans+TC:wght@400;500;700;900&display=swap" rel="stylesheet" />

    <!-- Libraries -->
    <script src="https://cdn.jsdelivr.net/npm/es6-promise@4/dist/es6-promise.auto.min.js" defer></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js" defer></script>

{_get_styles()}
</head>
<body>
    <div class="container">
        <div class="card" data-doc-type="{doc_type}">
            
            <!-- Header -->
            <div class="header">
                <div class="brand">
                    <h1 data-field-key="company_name_zh" contenteditable="true">{company_name_zh or "公司名稱"}</h1>
                    <div class="en" data-field-key="company_name_en" contenteditable="true">{company_name_en or "COMPANY NAME, LTD."}</div>
                    <span class="pill" data-field-key="company_location" contenteditable="true">{company_location or "Location • Industry"}</span>
                </div>
                <div class="meta">
                    <div>
                        <span>[編號]</span>
                        <strong data-field-key="document_number" contenteditable="true">{config["number_prefix"]}-XXX-YY-NO-VER</strong>
                    </div>
                    <div>
                        <span>日期</span>
                        <strong data-field-key="document_date" contenteditable="true">{current_date}</strong>
                    </div>
                </div>
            </div>

            <!-- Title -->
            <div class="title">{config["title_zh"]} {config["title_en"]}</div>
            <div class="subtitle">— {config["subtitle"]} —</div>

            <!-- Customer Info -->
            <div class="section grid-2" data-section="Customer">
                <div class="kv">
                    <div class="label">客戶</div>
                    <div><strong data-field-key="customer_name" contenteditable="true"></strong></div>
                </div>
                <div class="kv">
                    <div class="label">電話</div>
                    <div><span class="muted" data-field-key="customer_phone" contenteditable="true"></span></div>
                </div>
                <div class="kv">
                    <div class="label">地址</div>
                    <div><span class="muted" data-field-key="customer_address" contenteditable="true"></span></div>
                </div>
            </div>

            <!-- Project Name -->
            <div class="section" data-section="Project">
                <div class="badge">
                    項目名稱
                    <span class="sub" data-field-key="project_name" contenteditable="true"></span>
                </div>
            </div>

            <!-- Line Items Table -->
            <div class="table-wrap" data-section="Line Items">
                <table data-field-key="line_items">
                    <colgroup>
                        <col style="width:50px">
                        <col>
                        <col style="width:68px">
                        <col style="width:68px">
                        <col style="width:120px">
                        <col style="width:120px">
                    </colgroup>
                    <thead>
                        <tr>
                            <th class="num">序號</th>
                            <th>內容</th>
                            <th class="num">數量</th>
                            <th class="num">單位</th>
                            <th class="right">單價（澳門元）</th>
                            <th class="right">小計（澳門元）</th>
                        </tr>
                    </thead>
                    <tbody data-line-items>
                        <tr class="empty-row">
                            <td colspan="6" class="empty-cell">
                                Line items will appear here
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>

            <!-- Action Buttons (hidden in print) -->
            <div class="section no-print">
                <div class="btns">
                    <button class="btn primary" type="button">＋ 添加項目</button>
                    <button class="btn" type="button">清空所有</button>
                    <button class="btn" type="button">導出PDF</button>
                </div>
            </div>

            <!-- Total -->
            <div class="section" data-section="Totals">
                <div class="total">
                    <div class="total-card">
                        <div class="total-row" data-field-key="total_amount">
                            <span>合計</span>
                            <span class="value"><strong>MOP $0.00</strong></span>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Footer / Remarks -->
            <div class="footer" data-section="Remarks">
                <p data-field-key="remarks" contenteditable="true">
                    備註：<br />
                    1. 本報價不包括任何文件運輸及提交工作。<br />
                    2. 本報價有效期為30天。<br />
                    3. 付款條款：簽約時支付50%，完成後支付餘額。
                </p>
            </div>

            <!-- Signature Section -->
            <div class="signature-section" data-section="Signatures">
                <div class="signature-box">
                    <div class="signature-header">簽署確認 Signature Confirmation</div>
                    <div class="signature-content">
                        <div class="signature-column">
                            <div class="signature-field">
                                <label>報價方：</label>
                                <div class="value" data-field-key="issuer_signature"></div>
                            </div>
                            <div class="signature-field">
                                <label>日期：</label>
                                <div class="value" data-field-key="issuer_date"></div>
                            </div>
                        </div>
                        <div class="signature-column">
                            <div class="signature-field">
                                <label>客戶確認：</label>
                                <div class="value" data-field-key="customer_signature"></div>
                            </div>
                            <div class="signature-field">
                                <label>日期：</label>
                                <div class="value" data-field-key="customer_date"></div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

        </div>
    </div>
</body>
</html>'''


def _get_styles() -> str:
    """Return the embedded CSS styles matching the reference design."""
    return '''<style>
    :root {
        --bg: #f7f7f8;
        --card: #ffffff;
        --ink: #0f172a;
        --muted: #64748b;
        --border: #e5e7eb;
        --brand: #111827;
        --accent: #0ea5e9;
        --row: #fafafa;
        --danger: #ef4444;
    }

    * { box-sizing: border-box; }

    html, body {
        margin: 0;
        padding: 0;
        background: var(--bg);
        color: var(--ink);
        font: 14px/1.6 "Inter", "Noto Sans TC", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Apple Color Emoji", "Segoe UI Emoji", "Segoe UI Symbol";
    }

    .container {
        max-width: 960px;
        margin: 40px auto;
        padding: 24px;
    }

    .card {
        background: var(--card);
        border-radius: 16px;
        box-shadow: 0 10px 25px rgba(0,0,0,0.06);
        overflow: hidden;
        border: 1px solid var(--border);
    }

    /* Header */
    .header {
        padding: 28px 28px 8px;
        border-bottom: 1px solid var(--border);
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
    }

    .brand {
        display: flex;
        flex-direction: column;
        gap: 6px;
    }

    .brand h1 {
        margin: 0;
        font-size: 22px;
        letter-spacing: 1.2px;
        font-family: "Noto Sans TC", Inter, sans-serif;
    }

    .brand .en {
        font-weight: 600;
        font-size: 12px;
        color: var(--muted);
        letter-spacing: 0.6px;
    }

    .meta {
        display: grid;
        gap: 6px;
        font-size: 13px;
        min-width: 280px;
    }

    .meta div {
        display: flex;
        justify-content: space-between;
        gap: 12px;
    }

    .pill {
        display: inline-block;
        border: 1px solid var(--border);
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 12px;
        color: var(--muted);
        width: max-content;
    }

    /* Title */
    .title {
        padding: 14px 28px 0;
        font-size: 24px;
        font-weight: 800;
        text-align: center;
        letter-spacing: 1px;
    }

    .subtitle {
        text-align: center;
        color: var(--muted);
        margin-top: 0;
        margin-bottom: 12px;
        font-size: 12px;
    }

    /* Sections */
    .section {
        padding: 20px 28px;
    }

    .grid-2 {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 20px;
    }

    .kv {
        display: grid;
        gap: 4px;
    }

    .kv .label {
        color: var(--muted);
        font-size: 12px;
    }

    .badge {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: #111827;
        color: #fff;
        border-radius: 999px;
        padding: 6px 12px;
        font-weight: 700;
        letter-spacing: 0.5px;
        font-size: 12px;
    }

    .badge .sub {
        opacity: 0.9;
        font-weight: 600;
    }

    /* Table */
    .table-wrap {
        padding: 0 28px;
    }

    table {
        width: 100%;
        table-layout: fixed;
        border-collapse: separate;
        border-spacing: 0;
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }

    thead th {
        background: var(--row);
        color: var(--muted);
        font-weight: 700;
        text-align: left;
        font-size: 12px;
        padding: 10px;
        border-bottom: 1px solid var(--border);
    }

    tbody td {
        padding: 10px;
        border-bottom: 1px solid var(--border);
        vertical-align: middle;
    }

    tbody tr:last-child td {
        border-bottom: none;
    }

    tbody tr:hover {
        background: var(--row);
    }

    .num {
        text-align: center;
        white-space: nowrap;
    }

    .right {
        text-align: right;
        white-space: nowrap;
    }

    .muted {
        color: var(--muted);
    }

    .empty-cell {
        text-align: center;
        color: var(--muted);
        font-style: italic;
        padding: 40px 10px !important;
    }

    /* Buttons */
    .btns {
        display: flex;
        gap: 10px;
        flex-wrap: wrap;
        margin: 10px 0 16px;
    }

    .btn {
        appearance: none;
        border: 1px solid var(--border);
        background: #fff;
        border-radius: 10px;
        padding: 8px 12px;
        cursor: pointer;
        font-weight: 600;
        font-size: 14px;
    }

    .btn.primary {
        background: #0ea5e9;
        color: #fff;
        border-color: #0ea5e9;
    }

    .btn.danger {
        border-color: var(--danger);
        color: var(--danger);
        background: #fff;
    }

    /* Total */
    .total {
        display: flex;
        justify-content: flex-end;
        padding: 16px 0 0;
    }

    .total-card {
        min-width: 340px;
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }

    .total-row {
        display: flex;
        justify-content: space-between;
        padding: 12px 16px;
        font-weight: 600;
        border-bottom: 1px solid var(--border);
    }

    .total-row:last-child {
        border-bottom: none;
        background: #fafafa;
        font-size: 18px;
    }

    .total-row .value {
        font-family: "SF Mono", Monaco, "Cascadia Code", monospace;
    }

    /* Footer */
    .footer {
        padding: 22px 28px 28px;
        color: var(--muted);
        font-size: 12px;
    }

    .footer p {
        margin: 0;
        line-height: 1.8;
    }

    /* Signature Section */
    .signature-section {
        padding: 0 28px 28px;
    }

    .signature-box {
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }

    .signature-header {
        background: var(--row);
        padding: 12px 20px;
        font-weight: 700;
        font-size: 14px;
        border-bottom: 1px solid var(--border);
    }

    .signature-content {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 20px;
        padding: 20px;
        min-height: 120px;
    }

    .signature-column {
        display: flex;
        flex-direction: column;
        gap: 16px;
    }

    .signature-field {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 14px;
    }

    .signature-field label {
        font-weight: 600;
        white-space: nowrap;
        font-size: 16px;
    }

    .signature-field .value {
        flex: 1;
        border-bottom: 1px solid var(--border);
        padding: 4px 0;
        min-width: 0;
        min-height: 24px;
    }

    /* Editable fields */
    [contenteditable="true"] {
        outline: 2px dashed transparent;
        border-radius: 6px;
        transition: outline-color 0.15s, background 0.15s;
    }

    [contenteditable="true"]:focus {
        outline-color: #dbeafe;
        background: #f8fafc;
    }

    /* Input styling */
    input[type="number"]::-webkit-outer-spin-button,
    input[type="number"]::-webkit-inner-spin-button {
        -webkit-appearance: none;
        margin: 0;
    }

    input[type="number"] {
        -moz-appearance: textfield;
    }

    .cell-input {
        width: 100%;
        border: none;
        background: transparent;
        font: inherit;
    }

    .cell-input.num {
        text-align: center;
    }

    .cell-input.price {
        text-align: right;
    }

    .cell-desc {
        overflow-wrap: anywhere;
        word-break: break-word;
    }

    /* Responsive */
    @media (max-width: 860px) {
        .grid-2 {
            grid-template-columns: 1fr;
        }
        .signature-content {
            grid-template-columns: 1fr;
        }
        .header {
            flex-direction: column;
        }
        .meta {
            min-width: auto;
            width: 100%;
        }
        .total-card {
            min-width: auto;
            width: 100%;
        }
        .right, .num {
            text-align: left;
        }
        .table-wrap {
            max-width: 100%;
            overflow-x: auto;
        }
    }

    /* Print */
    @media print {
        html, body {
            background: #fff;
        }
        .container {
            margin: 0;
            padding: 0;
            max-width: none;
        }
        .card {
            border: none;
            box-shadow: none;
            border-radius: 0;
        }
        .no-print,
        .btns {
            display: none !important;
        }
        [contenteditable="true"]:focus {
            outline: none;
            background: transparent;
        }
        .signature-section {
            page-break-inside: avoid;
            display: block !important;
        }
        .footer {
            page-break-inside: avoid;
        }
    }
</style>'''
