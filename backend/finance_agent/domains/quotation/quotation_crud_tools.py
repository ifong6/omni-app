from langchain_core.tools import Tool
from finance_agent.domains.quotation.tools.crud_tools.create_quotation_no_tool import create_quotation_no_tool
from finance_agent.domains.quotation.tools.crud_tools.get_job_no_by_project_name_tool import get_job_no_by_project_name_tool
from finance_agent.domains.quotation.tools.crud_tools.get_job_no_by_client_name_tool import get_job_no_by_client_name_tool
from finance_agent.domains.quotation.tools.crud_tools.extract_quotation_info_tool import extract_quotation_info_tool
from finance_agent.domains.quotation.tools.crud_tools.create_quotation_in_db import create_quotation_in_db
from finance_agent.domains.quotation.tools.crud_tools.update_quotation_tool import update_quotation_tool
from finance_agent.domains.quotation.tools.crud_tools.add_quotation_item_tool import add_quotation_item_tool
from finance_agent.domains.quotation.tools.crud_tools.update_quotation_remarks_tool import update_quotation_remarks_tool
from finance_agent.domains.quotation.tools.crud_tools.update_quotation_signer_tool import update_quotation_signer_tool
from finance_agent.domains.quotation.tools.crud_tools.update_quotation_status_tool import update_quotation_status_tool
from finance_agent.domains.quotation.tools.fill_and_render_quotation_tool import fill_and_render_quotation_tool
from finance_agent.domains.quotation.tools.query_tools.find_quotation_items_by_quo_no import find_quotation_items_by_quo_no
from finance_agent.services.history_lookup import history_look_up


def history_look_up_tool(tool_input) -> dict | str:
    """Agent-facing wrapper: input is a plain string (client name, quotation
    number, or job number); returns the resolved quotation's saved data."""
    text = str(tool_input or "").strip().strip('"').strip("'")
    found = history_look_up(text, client_hint=text)
    if not found:
        return f"history_look_up: no quotation found matching '{text}'"
    return found

# Quotation creation calls exactly these five tools, in order:
#   1. get_job_no_by_project_name_tool  (or get_job_no_by_client_name_tool when the
#      request names a client; SKIP step 1 entirely if job_no is already in context)
#   2. create_quotation_no_tool
#   3. extract_quotation_info_tool   (client info comes from the conversation
#      context — it is NOT stored with the job and there is no lookup tool)
#   4. create_quotation_in_db
#   5. fill_and_render_quotation_tool
# update_quotation_tool is ONLY for editing EXISTING fields (client address/phone,
#   or changing an existing line item's values).
# add_quotation_item_tool is for APPENDING a new line item to an existing quotation.
# update_quotation_status_tool is ONLY for reporting a real-world lifecycle event
#   (sent to client / signed by client) — not for editing quotation content.
quotation_crud_tools = [
    Tool(
        name="get_job_no_by_project_name_tool",
        func=get_job_no_by_project_name_tool,
        description="""STEP 1 (by PROJECT): Fetch job number by project title/name (NOT job number).
        Input: Project title string (e.g., "校園實驗室消防安全檢測"). Fuzzy + case-insensitive.
        Output: Job number string (e.g., "JCP-25-04-1"); or "MULTIPLE: ..." if several jobs
        match (then ask the user which one — do NOT retry); or "NOT_FOUND: ..." (ask the user).
        Example: get_job_no_by_project_name_tool("校園實驗室消防安全檢測") → "JCP-25-04-1"
        SKIP this step entirely if a job_no is already given in the [PRE-EXTRACTED CONTEXT] —
        go straight to STEP 2 with that job_no."""
    ),
    Tool(
        name="get_job_no_by_client_name_tool",
        func=get_job_no_by_client_name_tool,
        description="""STEP 1 (by CLIENT): Fetch job number when the request names a CLIENT/company
        rather than a project (e.g. "make a quotation for CCC大樓業主"). Fuzzy + case-insensitive.
        Input: Client/company name string (e.g., "CCC大樓業主").
        Output: Job number string; or "MULTIPLE: ..." if the client has several jobs (then ask the
        user which one — do NOT retry); or "NOT_FOUND: ..." (ask the user).
        SKIP this step if a job_no is already given in the [PRE-EXTRACTED CONTEXT]."""
    ),
    Tool(
        name="create_quotation_no_tool",
        func=create_quotation_no_tool,
        description="""STEP 2: Generate quotation number from job number.
        Input: Job number from step 1 (e.g., "JCP-25-04-1")
        Output: {"quotation_no": "Q-JCP-25-04-1", "revision_str": "00", "job_no": "JCP-25-04-1"}
        Example: create_quotation_no_tool("JCP-25-04-1") → {"quotation_no": "Q-JCP-25-04-1", "revision_str": "00", "job_no": "JCP-25-04-1"}
        IMPORTANT: Keep the "job_no" from this output — pass it into STEP 4 (create_quotation_in_db)
        so the quotation stays linked to this exact job."""
    ),
    Tool(
        name="extract_quotation_info_tool",
        func=extract_quotation_info_tool,
        description="""STEP 3: Extract structured quotation info using LLM.
        Input: JSON dict with {"user_input": "...", "client_info": {"name": "...", "address": "...", "phone": "..."}, "quotation_no": "from step 2"}
        Build client_info YOURSELF from the conversation and the [PRE-EXTRACTED CONTEXT]
        (customer_name, customer_address, customer_phone). There is NO lookup tool for
        client info — use empty strings for parts the user didn't provide.
        Output: QuotationInfo object with project items, amounts, etc.
        Example: extract_quotation_info_tool({"user_input": "items: 區域A 12,500mop...", "client_info": {"name": "澳門科技大學", "address": "", "phone": ""}, "quotation_no": "Q-JCP-25-04-1"})
        IMPORTANT: Pass as JSON dict, not plain string!"""
    ),
    Tool(
        name="create_quotation_in_db",
        func=create_quotation_in_db,
        description="""STEP 4: Save quotation to database.
        Input: Pass the output from extract_quotation_info_tool directly as extracted_info, PLUS the
        job_no from step 2's output. JSON format:
        {"extracted_info": <output_from_step_3>, "quotation_no": "Q-JCP-25-04-1", "revision_str": "00", "job_no": "JCP-25-04-1"}
        IMPORTANT: For extracted_info, use the EXACT output from extract_quotation_info_tool (the QuotationInfo with all fields).
        IMPORTANT: job_no MUST be the exact "job_no" value returned by STEP 2 (create_quotation_no_tool) —
        this is how the quotation gets linked to the job; do NOT omit it or guess a different value.
        Just structure it as: {"extracted_info": {all the fields from step 3 output}, "quotation_no": "...", "revision_str": "00", "job_no": "..."}
        Output: {"success": True, "quotation_no": "...", "items_inserted": 2}"""
    ),
    Tool(
        name="fill_and_render_quotation_tool",
        func=fill_and_render_quotation_tool,
        description="""STEP 5 (FINAL): Fill the client's quotation template and render it for the UI.
        Input: Quotation number string from step 2 (e.g., "Q-JCP-25-04-1")
        Locates the quotation template for the client, inserts the saved quotation
        data, and returns the rendered document for display.
        Output: {"success": True, "quotation_no": "...", "template_name": "...", ...}
        Call this LAST, right after create_quotation_in_db succeeds — then give your final answer."""
    ),
    Tool(
        name="update_quotation_tool",
        func=update_quotation_tool,
        description="""Update an EXISTING quotation — ONLY when the user explicitly asks to update/modify a quotation
        (including adding/changing the client's address or phone shown on it).
        NEVER call this during quotation creation: client info and items are already captured
        correctly at extraction time (step 3) and saved in step 4.
        Identify the quotation with quo_no (e.g. "Q-JCP-26-02-1") OR job_no (e.g. "JCP-26-02-1") —
        a job number is resolved to that job's latest quotation, so you do NOT need to look up the quo_no first.
        Client address → client_address, client phone → client_phone, client name → client_name.
        To change ONE line item, target it with item_id (from find_quotation_items_by_quo_no) or
        item_description (its full text or just its heading, e.g. "外牆及結構"); without either,
        the change applies to EVERY item. Change one item per call.
        Can update: client_name, client_address, client_phone, project_item_description, sub_amount
        (the line subtotal = quantity x unit price), unit_price (sets sub_amount from the quantity),
        quantity, unit, currency, revision, date_issued.
        The total is recomputed automatically from the items — never pass total_amount.
        Item heading and sub-points (細項): pass heading (the item's title, only when renaming it) and/or
        sub_points (a list of strings, the item's COMPLETE new list of sub-points, without numbers, in the
        user's exact words incl. commas inside a point — the tool tidies line endings) — the
        tool lays them out and numbers them with the item's position ("外牆及結構\n2.1 …\n2.2 …").
        Never write numbered sub-point text into project_item_description yourself.
        The user's numbering decides: each "第X點" (point X) is exactly one sub_point, word for word —
        never split or merge them; "第X項" is the item to change.
        - "第二項…細項改為兩點：A；B" -> {"item_description": "外牆及結構", "sub_points": ["A", "B"]}
        - "第三項…第二點改為：X" -> sub_points = the current points with the 2nd replaced by X
        - "第六項…加一個細項：Y" -> sub_points = the current points + ["Y"]
        - "第四項標題改為供排水系統" -> {"item_description": "公排水系統", "heading": "供排水系統"}
        Adding / changing a sub-point of an existing item is ALWAYS this tool on that item —
        never add_quotation_item_tool.
        If the result starts with "Error", NOTHING was changed: fix the input and retry.
        IMPORTANT: First call find_quotation_items_by_quo_no to check current values — if the requested
        address/phone are ALREADY set to the same value, do NOT update; just report it's already set.
        After a successful update, call fill_and_render_quotation_tool with the same quo_no to return the
        refreshed document, then give your final answer.
        Example: update_quotation_tool({"job_no": "JCP-26-02-1", "client_address": "澳門中福商業中心", "client_phone": "28123456"})"""
    ),
    Tool(
        name="add_quotation_item_tool",
        func=add_quotation_item_tool,
        description="""Add a NEW line item to an EXISTING quotation (e.g. user says "add another
        item 2000 mop" or "add 頂燈支架計算 5000" after a quotation was created/previewed).
        Use this — NOT update_quotation_tool — whenever the user wants to APPEND a new priced item.
        NOT for a sub-point / detail (細項) of an existing item: that is update_quotation_tool on that item.
        Identify the quotation with quo_no (e.g. "Q-JCP-26-02-1") OR job_no (e.g. "JCP-26-02-1").
        Pass EVERY new item the request lists in ONE call, as "items": [ {…item 1…}, {…item 2…} ] —
        "加多兩項，第四項…第五項…" = items with TWO entries. Never leave an item out; each entry is
        described the same way. Each item is described with:
          - heading: the item's name in the user's exact words, WITHOUT the 第X項 marker and
            WITHOUT the price. Dictated text often runs the amount onto the title with no comma —
            that amount is the price, not part of the name: "第三項天台及平台防水效能六千八" →
            heading "天台及平台防水效能", unit_price 6800 (六千八 = 6800, 一萬七 = 17000, 七千八 = 7800);
          - sub_points: its details as a list, one entry per point, word for word, KEEPING the
            user's 第一點 / 第二點 marker at the start of each ("第一點，現場目視檢測") — the tool
            turns them into the item's numbers (e.g. 5.1, 5.2), removes the markers and tidies
            line endings; omit when there are none.
        Price: unit_price (price per unit as said) + quantity + unit ("項", "部", …); the tool
        computes the line amount. "兩部，每部兩千四百蚊" → quantity 2, unit "部", unit_price 2400.
        "唔收費" → unit_price 0.
        Call it ONCE with all the new items, then render once.
        The shared total_amount is recomputed automatically across all items.
        After it succeeds, check that the result says it added as many items as the request lists,
        call fill_and_render_quotation_tool with the same quo_no to refresh the preview, then give
        your final answer — naming only the items the result says were added.
        Example ("加多兩項，第四項供排水系統六千八，第一點…第二點…，第五項電力設施六千八，第一點…"):
        add_quotation_item_tool({"quo_no": "Q-JCP-26-02-2", "items": [
          {"heading": "供排水系統", "sub_points": ["第一點，大廈的水池、沙井及公共空間的供排水管的設備情況進行目視檢測", "第二點，水泵檢測"],
           "quantity": 1, "unit": "項", "unit_price": 6800},
          {"heading": "電力設施", "sub_points": ["第一點，以目視檢測及紅外線熱成像方式對大廈樓層間電箱檢測", "第二點，對大廈QC電箱進行紅外線熱成像進行檢測"],
           "quantity": 1, "unit": "項", "unit_price": 6800}]})"""
    ),
    Tool(
        name="update_quotation_remarks_tool",
        func=update_quotation_remarks_tool,
        description="""Change the REMARKS (備註 / 附註 / notes / terms) at the bottom of an EXISTING quotation —
        not its items. Input JSON: {"quo_no": "Q-…" (or "job_no"), "points": ["…", "…"], "mode": "append" | "replace"}.
          - points: the new remark lines in the user's words, one per point, WITHOUT 第一點 / 1. markers
            (the tool numbers them).
          - mode: set it ONLY when the user clearly said which:
              "append"  — 加 / 加多 / 補充 / 再加一點 / add (keep the existing remarks, add these after them);
              "replace" — 取代 / 覆蓋 / 全部換成 / 只要這兩點 / 刪除原有 / replace / overwrite.
            "改為 / 改成 / change to" alone is ambiguous: leave mode out. The tool then changes nothing and
            returns the current remarks — give a final_answer showing them and asking whether to ADD the
            new points or REPLACE the existing remarks.
          - When the user is answering that question (e.g. "取代", "覆蓋", "加上去"), take the points from the
            earlier conversation and call again with the mode they chose.
        After it succeeds, call fill_and_render_quotation_tool with the same quo_no, then give your final answer.
        Example: update_quotation_remarks_tool({"quo_no": "Q-JICP-26-01-1", "points": ["具體測試項目需按現場情況及與管理機關協商作最終決定", "本報價已包括二零二五年的升降機檢測"], "mode": "replace"})"""
    ),
    Tool(
        name="update_quotation_signer_tool",
        func=update_quotation_signer_tool,
        description="""Change WHO SIGNS an EXISTING quotation — the caption under each signature line
        (簽名 / 簽署人 / 簽名確認 / 由…簽 / signatory / signed by). The template's default captions
        (客戶簽名 Customer Signature / 公司代表 Company Representative) are often not who really signs.
        Input JSON: {"quo_no": "Q-…" (or "job_no"), "customer_signer": "…", "company_signer": "…"}
          - customer_signer: the CLIENT side's caption, e.g. "管理機關主席簽名確認", "業主代表".
          - company_signer: OUR side's caption — title and/or name, e.g. "技術員 XXX", "項目經理 陳大文".
          - Pass only the side(s) the user mentioned; the other keeps its caption.
          - Keep the user's wording (title + name as said); do not translate or add English.
        After it succeeds, call fill_and_render_quotation_tool with the same quo_no, then give your final answer.
        Example: update_quotation_signer_tool({"quo_no": "Q-JICP-26-01-1", "customer_signer": "管理機關主席簽名確認", "company_signer": "技術員 XXX"})"""
    ),
    Tool(
        name="update_quotation_status_tool",
        func=update_quotation_status_tool,
        description="""Update a quotation's status when the user reports a real-world lifecycle
        event — NOT for creating or editing quotation content (use create_quotation_in_db /
        update_quotation_tool / add_quotation_item_tool for that).
        Call with status='ISSUED' when the user says the quotation was sent/issued to the client
        (e.g. "mark Q-JCP-26-02-1 as sent", "I sent the quote to the client").
        Never call it to mark a quotation signed/accepted: "Signed" is set automatically when
        the company representative signs the quotation in the app (Preview -> Summary ->
        Signatures). If the user asks to mark it signed, tell them to sign it there instead.
        Identify the quotation with quo_no (e.g. "Q-JCP-26-02-1") OR job_no (e.g. "JCP-26-02-1") —
        a job number resolves to that job's latest quotation.
        Allowed transition: CREATED -> ISSUED. Moving backward is not supported — tell the user
        a status change can't be undone this way if they ask.
        Example: update_quotation_status_tool({"job_no": "JCP-26-02-1", "status": "ISSUED"})"""
    ),
    Tool(
        name="history_look_up",
        func=history_look_up_tool,
        description="""Look up a client's LATEST quotation (or a specific one) and get its saved
        line items + client info. Input: a plain string — a client/company name (e.g. "BBB建築工程有限公司"),
        a quotation number (e.g. "Q-JCP-26-02-1"), or a job number (e.g. "JCP-26-02-1").
        Output: {quo_no, client_name, client_address, client_phone, project_name, items}.
        Use this FIRST when the user references a company or past work without giving full details
        (e.g. "issue an invoice for ABC company") — never ask the user for info this can provide."""
    ),
    Tool(
        name="find_quotation_items_by_quo_no",
        func=find_quotation_items_by_quo_no,
        description="""Read an existing quotation's saved line items and client info (client_name,
        client_address, client_phone, amounts). Input: the quotation number string (e.g. "Q-JCP-26-02-1").
        Use this BEFORE update_quotation_tool to check whether the client's address/phone are already
        present, so you don't overwrite identical values. Returns a list of item records (empty if none)."""
    ),
]
