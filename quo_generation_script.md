# Omni quotation test script: build Q-JICP-26-01-1 over several days

- **Job:** JICP-26-01-1 (CCC大樓公共部分樓宇檢測, client CCC大樓業主)
- **Final target:** 7 items, total 50,000 MOP

> **Current state (Dec 9):** items 1–4 exist, total 30,600 MOP. Continue from **Step 3b** (第五項).

---

## Step 1 (Day 1): Job page → ⋯ → Create Quotation

> 第一項，提供檢測結果分析及維修方案，唔收費。第二項，外牆及結構，一萬七千蚊，第一點，外牆：使用航拍機為大廈所有外露的外牆以紅外線熱成像進行檢測；第二點，內牆：進行以目視檢測、空鼓錘敲擊方式檢查大廈所有公共位置的結構、牆身，以紅外線熱成像進行檢測。

- Asks for address/phone → reply `skip`
- Asks for the units of 第一項 and 第二項 → reply `全部都是項`
- **Total: 17,000 MOP**

---

## Step 2 (Day 1, later, same chat)

> 報價單加多一項。第三項，天台及平台防水效能，六千八，第一點，現場目視檢測；第二點，紅外線熱像檢測，於天台或天台下層單位進行檢測。

- Asks for the unit of 第三項 → reply `項`
- **Total: 23,800 MOP**

---

## Step 3 (Day 2, new chat): Omni tab → new conversation

> CCC大樓公共部分樓宇檢測嘅報價單加多兩項。第四項，供排水系統，六千八，第一點，大廈的水池、沙井及公共空間的供排水管的設備情況進行目視檢測；第二點，於天面或大廈其他公共部份進行末端水壓測試；第三點，水泵檢測。
> 第五項，電力設施，六千八，第一點，以目視檢測及紅外線熱成像方式對大廈樓層間電箱檢測；第二點，對大廈QC電箱進行紅外線熱成像進行檢測；第三點，對消防、供排水等設備電箱進行紅外線熱成像檢測。

- Asks for the units of 第四項 and 第五項 → reply `都是項`
- **Total: 37,400 MOP**

### Step 3b: only 第五項

Use this one now, since 第四項 is already in.

> 報價單加多一項。第五項，電力設施，六千八，第一點，以目視檢測及紅外線熱成像方式對大廈樓層間電箱檢測；第二點，對大廈QC電箱進行紅外線熱成像進行檢測；第三點，對消防、供排水等設備電箱進行紅外線熱成像檢測。

- Asks for the unit of 第五項 → reply `項`
- **Total: 37,400 MOP**

---

## Step 4 (Day 3): Job page chat bar ("Ask Omni about this job…")

> 繼續個報價單，再加兩項。第六項，升降機類設備，兩部，每部兩千四百蚊，第一點，聘請在土地工務局註冊的升降機檢測實體為大廈兩部電梯來進行檢測，需符合第14/2022號法律《升降設備安全法律制度》。
> 第七項，消防設施，七千八，第一點，目視方式對大廈防煙門、花灑及花灑管道外表、消防水池及應急燈設備進行分析及記錄設備狀況；第二點，以下項目將會由專業的消防年檢公司完成：固定自動灑水式滅火系統，同消防喉及消防喉轆系統。

- Asks for the unit of 第七項 only (第六項 already says 兩部) → reply `項`
- **Final total: 50,000 MOP, 7 items**

---

## What to check at each step

- **Every 第X項 is added, none skipped.** The server log shows:
  - `[CHECK] … request adds N item(s) (said N, model N)`
  - `[CHECK] retry 1: missing …`, only if one was missed
- **Item titles have no price in them,** e.g. 「天台及平台防水效能」, not 「…六千八」.
- **Omni's reply:**
  - says what was added and the new total
  - invites you to review or ask for changes
  - once the quotation is created, asks about issuing an invoice
- **Job page → Activity → Quotations:** one row per step ("Item added" / "2 items added").
- **Edit Quotation:** you can change items or add new ones, then Save.

> **Tip:** dictation may drop commas (e.g. 「第三項天台及平台防水效能六千八」). That's fine: the price is taken out of the title.
