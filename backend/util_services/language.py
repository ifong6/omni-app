"""Reply language — English, Traditional Chinese or Simplified Chinese only.

omni-staged.yaml -> languages. The GOLDEN REFERENCE is the language of the
user's LAST message:

    begin_turn(session_id, message)   # once per API request (main_server.py)
    reply_language(session_id)        # what every reply-writing node uses
    instruction(lang)                 # the YAML instruction for prompts
    enforce(reply, lang)              # check the reply; rewrite once if wrong

Detection judges the user's own words, not names: job/quotation numbers,
amounts and currency codes are removed first, and in a message mixing English
words and Chinese the sentence frame decides ("create a new job for
測試建築有限公司" is English). A message with no language of its own
("1", "all", "ok", "skip") keeps the user's previous language.
"""

from __future__ import annotations

import re
import threading
from contextvars import ContextVar
from functools import lru_cache
from typing import Dict, Iterable, List, Literal, Optional

from pydantic import BaseModel, Field

from util_services.prompt_registry import get_prompt, languages, trace

ENGLISH, TRADITIONAL, SIMPLIFIED = "english", "traditional_chinese", "simplified_chinese"

# Traditional / Simplified character pairs, only where the simplified form is
# not also normal in Traditional text (so 台, 后, 准, 只, 表, 制, 系 are left out).
_PAIRS = (
    "這这個个們们來来時时說说對对會会為为國国學学後后過过還还現现進进種种與与點点從从關关"
    "機机經经發发樣样問问題题頭头麼么實实沒没當当動动應应開开長长間间區区產产業业務务單单"
    "號号價价項项額额貨货數数據据設设計计檢检測测報报戶户聯联絡络電电話话專专確确認认謝谢"
    "請请幫帮給给讓让見见覺觉試试處处腦脑網网資资訊讯統统錄录記记條条寫写讀读聽听語语詢询"
    "議议論论識识調调樓楼層层牆墙築筑構构驗验費费變变換换訂订購购買买賣卖錢钱銀银帳账總总"
    "結结歡欢幾几無无嗎吗齊齐將将萬万華华東东車车門门陽阳陰阴習习書书畫画筆笔紙纸圖图際际"
    "隊队員员課课師师導导練练級级線线紅红綠绿藍蓝顏颜聲声體体醫医藥药療疗廠厂場场質质積积"
    "極极靈灵綜综維维護护頁页視视覽览標标範范圍围類类選选擇择預预備备補补償偿稅税張张夠够"
    "讚赞塊块歷历鐘钟筆笔紀纪係系狀状態态"
)
# Extra pairs used only to compare names written in either script (not for
# detection — some of these simplified forms are also used in Traditional).
_FOLD_ONLY = (
    "攝摄熱热輸输輕轻鋼钢鐵铁鋁铝橋桥樑梁頂顶燈灯撐撑連连氣气風风濾滤淨净潔洁衛卫廁厕庫库倉仓"
    "廳厅廚厨園园環环遷迁舊旧興兴裝装飾饰塗涂滲渗強强韌韧災灾險险鑑鉴鑒鉴證证權权屬属灣湾島岛"
    "莊庄鄉乡縣县廣广億亿雜杂簽签約约達达運运輛辆碼码臺台裡里於于啟启鬆松製制後后準准隻只錶表"
    "彎弯羅罗蘇苏鄧邓劉刘陳陈黃黄楊杨趙赵吳吴葉叶鍾钟馮冯禮礼麗丽傑杰寶宝貴贵豐丰銷销"
)
_FOLD = {t: s for t, s in zip(_PAIRS[0::2] + _FOLD_ONLY[0::2], _PAIRS[1::2] + _FOLD_ONLY[1::2])}

_TRAD = set(_PAIRS[0::2]) | {"臺", "裡", "於", "啟", "鬆"}
_SIMP = (set(_PAIRS[1::2]) - {"系"}) | {"于", "启"}   # 系 is also Traditional

_CJK = re.compile(r"[㐀-鿿豈-﫿]")
_CJK_RUN = re.compile(r"[㐀-鿿豈-﫿]+")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
# Things that never decide the language: job / quotation / invoice numbers,
# amounts, currency codes, emails, urls.
_NOISE = re.compile(
    r"https?://\S+|\S+@\S+|\b[A-Za-z]{1,6}(?:-[A-Za-z0-9]+)+\b|\d[\d,.\s]*|\b(?:mop|hkd|usd|rmb|cny|eur|pdf|ok)\b",
    re.IGNORECASE,
)
# Names inside a reply: anything in quotes/brackets, or a company name (CJK,
# possibly with single spaced letters like 明星係a B c公司) ending in a suffix.
_NAME_SPANS = re.compile(
    r"[「『“\"（(【][^」』”\"）)】]{1,60}[」』”\"）)】]"
    r"|[㐀-鿿](?:[㐀-鿿]|\s?[A-Za-z](?![A-Za-z])\s?){0,25}?(?:有限公司|公司|集團|集团|事務所|事务所)"
)

_lock = threading.Lock()
_turn_language: Dict[str, str] = {}
_turn_message: Dict[str, str] = {}
# Session of the finance run executing on this thread/context (set by the
# ReAct loop) so tools can match names to what the user actually typed.
_active_session: ContextVar[Optional[str]] = ContextVar("active_session", default=None)


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------

def _chinese_variant(text: str) -> str:
    trad = sum(ch in _TRAD for ch in text)
    simp = sum(ch in _SIMP for ch in text)
    if trad > simp:
        return TRADITIONAL
    if simp > trad:
        return SIMPLIFIED
    return languages().default_chinese


class _ClassifierOutput(BaseModel):
    language: Literal["english", "traditional_chinese", "simplified_chinese"] = Field(
        description="Language of the user's own words (names ignored)."
    )


@lru_cache(maxsize=512)
def _classify_mixed(text: str) -> str:
    from util_services.llm_wrapper import invoke_llm, workflow_model  # lazy: avoids import cycle
    try:
        out = invoke_llm(get_prompt("core.language_classifier", user_text=text), _ClassifierOutput,
                         llm_model=workflow_model())
        return out.language
    except Exception:
        return _chinese_variant(text)


def detect(text: str) -> Optional[str]:
    """Language of a user message, or None when it has no language of its own
    ("1", "1,3", "all", "ok", "skip")."""
    cleaned = _NOISE.sub(" ", text or "")
    cjk = len(_CJK.findall(cleaned))
    words = _LATIN_WORD.findall(cleaned)
    if not cjk:
        # One bare word ("skip", "all", "thanks") is too weak to switch language.
        return ENGLISH if len(words) >= 2 else None
    if not words:
        return _chinese_variant(cleaned)
    # Mixed: the sentence frame decides. Starts with an English word and has a
    # few of them -> English with Chinese names; starts with Chinese -> Chinese
    # with a loanword or two. Anything else -> ask the classifier.
    first = re.search(r"[A-Za-z]{2,}|[㐀-鿿豈-﫿]", cleaned)
    starts_latin = bool(first and first.group(0).isascii())
    if starts_latin and len(words) >= 2:
        return ENGLISH
    if not starts_latin and len(words) <= 2:
        return _chinese_variant(cleaned)
    return _classify_mixed(text.strip())


def _from_history(session_id: Optional[str]) -> Optional[str]:
    """Language of the user's own earlier messages (newest first), skipping text sent by buttons."""
    if not session_id:
        return None
    from util_services.conversation_memory import get_history  # lazy: avoids import cycle
    skip = _button_text.get(session_id, set())
    for m in reversed(get_history(session_id)):
        if m["role"] == "user" and m["content"] not in skip and (lang := detect(m["content"])):
            return lang
    return None


def resolve(message: str, session_id: Optional[str] = None) -> str:
    """Golden reference: the last user message; if it has no language of its
    own, the user's previous messages (newest first); else the default."""
    lang = detect(message) or _from_history(session_id)
    if lang:
        return lang
    if (text := (message or "").strip()) and _LATIN_WORD.search(text):
        return ENGLISH
    return languages().default


# --------------------------------------------------------------------------
# Per-request language
# --------------------------------------------------------------------------

# Text sent by buttons / chips in each session: never the user's own words, so never a language signal.
_button_text: Dict[str, set] = {}


def begin_turn(session_id: str, message: str, from_button: bool = False) -> str:
    """Fix this request's reply language from the user's message (call before the flow).
    A message sent by a button keeps the conversation's language (an English chip text
    must not flip a Chinese chat into English)."""
    if from_button:
        with _lock:
            if message:
                _button_text.setdefault(session_id, set()).add(message)
            previous = _turn_language.get(session_id)
        # Keep the previous turn's language. Else (server restarted) the user's own earlier messages; else the
        # chip's label — Omni writes chip labels in the conversation's language — and only then the default.
        lang = previous or _from_history(session_id) or detect(message) or resolve("", session_id)
    else:
        lang = resolve(message, session_id)
    with _lock:
        _turn_language[session_id] = lang
        _turn_message[session_id] = message or ""
    trace("language", session=session_id, message=(message or "")[:60], reply_in=lang)
    return lang


def reply_language(session_id: Optional[str] = None, fallback_text: Optional[str] = None) -> str:
    """This request's reply language (set by begin_turn), else resolved from text."""
    with _lock:
        lang = _turn_language.get(session_id or "")
    return lang or resolve(fallback_text or "", session_id)


def _definition(lang: str):
    return next((d for d in languages().supported if d.id == lang), languages().supported[0])


def instruction(lang: str) -> str:
    d = _definition(lang)
    return f"CRITICAL — reply language: {d.label}. {d.instruction.strip()}"


# --------------------------------------------------------------------------
# Output check
# --------------------------------------------------------------------------

def _strip_names(text: str, protected: Iterable[str] = ()) -> str:
    for name in sorted({p.strip() for p in protected if p and len(p.strip()) >= 2}, key=len, reverse=True):
        text = text.replace(name, " ")
    return _NOISE.sub(" ", _NAME_SPANS.sub(" ", text))


def matches(reply: str, lang: str, protected: Iterable[str] = ()) -> bool:
    """Is `reply` written in `lang`? Names are ignored: quoted / bracketed text,
    company names, and every string in `protected` (titles and clients the user
    or the data used — they stay as written even in another script)."""
    text = _strip_names(reply or "", protected)
    cjk = len(_CJK.findall(text))
    words = _LATIN_WORD.findall(text)
    letters = sum(len(w) for w in words)
    if cjk == 0 and not words:
        return True
    if lang == ENGLISH:
        # English prose (a few words at least) around Chinese titles is fine;
        # a reply that is mostly Chinese is not.
        return cjk == 0 or (len(words) >= 3 and cjk <= letters * 3)
    if letters > cjk * 2:          # mostly English sentences
        return False
    trad = sum(ch in _TRAD for ch in text)
    simp = sum(ch in _SIMP for ch in text)
    if lang == TRADITIONAL:
        return simp <= max(1, trad // 4)
    return trad <= max(1, simp // 4)


def protected_names(user_message: str = "", session_id: Optional[str] = None) -> List[str]:
    """Names that must not count as language: CJK runs the user typed, and the
    titles / clients / projects of the entities this conversation is working on."""
    names = [run for run in _CJK_RUN.findall(user_message or "") if len(run) >= 2]
    if session_id:
        try:
            from util_services import entity_memory  # lazy: avoids import cycle
            for items in entity_memory.get(session_id).values():
                for e in items:
                    names += [str(e[k]) for k in ("title", "client", "project") if e.get(k)]
        except Exception:
            pass
    return names


def enforce(reply: str, lang: str, protected: Iterable[str] = ()) -> str:
    """Return `reply` in `lang`: unchanged when it already is, else rewritten once."""
    protected = list(protected)
    if not isinstance(reply, str) or not reply.strip() or matches(reply, lang, protected):
        return reply
    from util_services.llm_wrapper import invoke_llm, workflow_model  # lazy: avoids import cycle

    class _Rewrite(BaseModel):
        message: str = Field(description="The rewritten message.")

    d = _definition(lang)
    try:
        out = invoke_llm(
            get_prompt("core.language_rewrite", language_label=d.label,
                       language_instruction=d.instruction.strip(), message=reply),
            _Rewrite,
            llm_model=workflow_model(),
        )
        fixed = (out.message or "").strip()
    except Exception as exc:
        print(f"[language] rewrite failed: {exc}")
        return reply
    trace("language.fix", want=lang, ok_after=matches(fixed, lang, protected), before=reply[:50], after=fixed[:50])
    return fixed or reply


# --------------------------------------------------------------------------
# Names stay exactly as written (never converted between scripts)
# --------------------------------------------------------------------------

def _fold(ch: str) -> str:
    return _FOLD.get(ch, ch)


@lru_cache(maxsize=1)
def _to_simplified():
    try:
        from opencc import OpenCC
        return OpenCC("t2s").convert
    except Exception:
        return None


def _same_char(x: str, y: str) -> bool:
    """x and y are one character in two scripts (牆 / 墙) — never two different characters (份 / 座)."""
    if x == y or _fold(x) == _fold(y):
        return True
    convert = _to_simplified()
    return bool(convert and _CJK.match(x) and _CJK.match(y) and convert(x) == convert(y))


def same_name(a: str, b: str) -> bool:
    """True when a and b are the same name, possibly with some characters in the
    other Chinese script (外墙检测 / 外牆檢測 / 外牆检测)."""
    if len(a) != len(b) or a == b:
        return a == b
    return all(_same_char(x, y) for x, y in zip(a, b))


def _find_variant(text: str, name: str) -> Optional[str]:
    n = len(name)
    for i in range(len(text) - n + 1):
        window = text[i:i + n]
        if window != name and same_name(window, name):
            return window
    return None


def restore_names(text: str, names: Iterable[str]) -> str:
    """Put every known name back exactly as written wherever the reply wrote it
    in the other script (明星系a B c公司 -> 明星係a B c公司)."""
    if not isinstance(text, str):
        return text
    for name in sorted({n for n in names if n and len(n) >= 2 and _CJK.search(n)}, key=len, reverse=True):
        while (variant := _find_variant(text, name)) is not None:
            text = text.replace(variant, name)
    return text


def set_active_session(session_id: Optional[str]):
    """Mark the session a finance run belongs to (returns a reset token)."""
    return _active_session.set(session_id)


def reset_active_session(token) -> None:
    _active_session.reset(token)


def active_reply_language() -> str:
    """The reply language of the session a finance run belongs to (for text a tool writes for the user)."""
    return reply_language(_active_session.get())


def user_texts(session_id: Optional[str] = None) -> List[str]:
    """What the user actually typed: this request's message, then earlier ones."""
    session_id = session_id or _active_session.get()
    if not session_id:
        return []
    with _lock:
        texts = [_turn_message.get(session_id, "")]
    try:
        from util_services.conversation_memory import get_history  # lazy: avoids import cycle
        texts += [m["content"] for m in reversed(get_history(session_id)) if m["role"] == "user"]
    except Exception:
        pass
    return [t for t in texts if t]


def as_user_wrote(value: Optional[str], session_id: Optional[str] = None) -> Optional[str]:
    """`value` spelled exactly as the user typed it, when the user typed it in
    another script (the agent wrote 外牆检测, the user typed 外墙检测)."""
    if not value or not _CJK.search(value):
        return value
    for text in user_texts(session_id):
        if value in text:
            return value
        if (variant := _find_variant(text, value)) is not None:
            return variant
    return value
