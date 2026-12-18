"""Loader for ``config/omni-staged.yaml`` — the single config for the chat workflow.

The YAML holds:
  intents    top-level router intents (core intent_analyzer)
  entities   fields the finance agent extracts (description + display name)
  workflows  finance actions the agent can actually run (id, needs, doc_type)
  fallback   fixed reply when a request matches no workflow
  debug      trace switch: one log line per routing decision
  prompts    node prompt templates, stored exactly as the model sees them

Usage:
    from util_services.prompt_registry import get_prompt, trace
    prompt = get_prompt("core.intent_analyzer", user_input=..., pending_context=..., allowed_intents=...)

Placeholders are ``{name}`` and are filled in one regex pass over the declared
variable names only, so JSON / JSX braces in prompts are left untouched.
Override the file path with the ``OMNI_PROMPTS_FILE`` env var.
"""

from __future__ import annotations

import fnmatch
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

DEFAULT_PROMPTS_FILE = Path(__file__).resolve().parent.parent / "config" / "omni-staged.yaml"


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

class IntentDef(BaseModel):
    id: str
    label: str
    description: str
    examples: List[str] = Field(default_factory=list)
    routes_to: Optional[str] = None


class FieldLabelDef(BaseModel):
    # Plain words for the field when Omni asks the user for it, per reply
    # language (keys = languages.supported ids). The field key itself is never
    # shown to the user. `english` is required; other languages fall back to it.
    label: Dict[str, str]
    # Optional short example appended when asking ("e.g. ...").
    example: Optional[str] = None

    @field_validator("label")
    @classmethod
    def _needs_english(cls, v: Dict[str, str]) -> Dict[str, str]:
        if not (v.get("english") or "").strip():
            raise ValueError("field label needs an `english` entry")
        return v


class EntityDef(FieldLabelDef):
    # Extraction guidance for the LLM that reads the user's message.
    description: str


class MissingDetailsDef(BaseModel):
    """How Omni asks for missing details (finance clarifier), per language id."""
    # Joins several field labels in the no-LLM backup question.
    separator: Dict[str, str] = Field(default_factory=lambda: {"english": ", "})
    # No-LLM backup question; {fields} = the joined plain labels.
    fallback: Dict[str, str] = Field(
        default_factory=lambda: {"english": "Could you tell me the {fields}? Then I can finish this for you."}
    )


class StepDef(BaseModel):
    label: str
    # Note: not called `on` — YAML 1.1 parses a bare `on` key as boolean True.
    trigger: List[str]

    @field_validator("trigger", mode="before")
    @classmethod
    def _as_list(cls, v):
        return [v] if isinstance(v, str) else v


class ProgressDef(BaseModel):
    first_step: str = "Understanding your request"
    steps: List[StepDef] = Field(default_factory=list)


class StepTypeDef(BaseModel):
    """How one kind of step is shown: icon name (clients map it to their icon
    set) and optional display text. Matching: first type whose trigger glob
    or label regex matches wins; otherwise `step_types.default`."""
    type: str
    icon: str
    text: Optional[str] = None            # e.g. "Loaded tool: {tool}"; vars: {label} {tool} {event}
    match_triggers: List[str] = Field(default_factory=list)   # fnmatch globs, e.g. "tool:*"
    match_labels: List[str] = Field(default_factory=list)     # regexes, case-insensitive


class StepTypesDef(BaseModel):
    default: str = "thought"
    types: List[StepTypeDef] = Field(default_factory=list)


class ActionDef(BaseModel):
    """Chip shown under a numbered list (e.g. the job list). Tapping it arms
    `intent`; the user then types which items: 1, 1,3, 1-3 or all."""
    label: str
    intent: str
    icon_key: str = "HiOutlineDocumentText"
    placeholder: str = "Which one? Type 1, 1,3, 1-3 or all"
    # What each picked item runs as; {job_no} {title} {client} are filled in.
    request: str = "{label} for job {job_no} ({title}, client {client})"


class WorkflowDef(BaseModel):
    intent: IntentDef
    needs: List[str] = Field(default_factory=list)
    doc_type: Optional[str] = None
    steps: List[StepDef] = Field(default_factory=list)
    actions: List[ActionDef] = Field(default_factory=list)
    # Chips shown instead when the list came back EMPTY (e.g. "New job").
    empty_actions: List[ActionDef] = Field(default_factory=list)
    # report:query only — metrics, periods, render rules, labels (read by report_engine).
    report: Optional[Dict[str, Any]] = None


class PromptDef(BaseModel):
    used_by: Optional[str] = None
    variables: List[str] = Field(default_factory=list)
    template: str
    # The prompt writes text the user reads: the shared `display_rules` are appended to it.
    user_facing: bool = False

    @model_validator(mode="after")
    def _variables_used(self) -> "PromptDef":
        missing = [v for v in self.variables if "{" + v + "}" not in self.template]
        if missing:
            raise ValueError(f"declared variables not used in template: {missing}")
        return self


class DebugDef(BaseModel):
    trace: bool = False
    # Per-request timing summary (graph nodes, LLM + tool calls) — util_services/timing.py.
    timing: bool = False


class FallbackDef(BaseModel):
    message: str
    translations: Dict[str, str] = Field(default_factory=dict)   # language id -> message


class LanguageDef(BaseModel):
    id: str
    label: str
    instruction: str


class LanguagesDef(BaseModel):
    default: str = "english"
    default_chinese: str = "traditional_chinese"
    supported: List[LanguageDef] = Field(default_factory=lambda: [
        LanguageDef(id="english", label="English", instruction="Reply ONLY in English."),
        LanguageDef(id="traditional_chinese", label="Traditional Chinese", instruction="只用繁體中文回覆."),
        LanguageDef(id="simplified_chinese", label="Simplified Chinese", instruction="只用简体中文回复."),
    ])

    @model_validator(mode="after")
    def _checks(self) -> "LanguagesDef":
        ids = {lang.id for lang in self.supported}
        allowed = {"english", "traditional_chinese", "simplified_chinese"}
        if not ids <= allowed:
            raise ValueError(f"languages.supported may only contain {sorted(allowed)}")
        for name in ("default", "default_chinese"):
            if getattr(self, name) not in ids:
                raise ValueError(f"languages.{name} '{getattr(self, name)}' is not a supported language")
        return self


class EntityMemoryDef(BaseModel):
    max_per_type: int = Field(default=10, ge=1)
    types: List[str] = Field(default_factory=lambda: ["jobs", "quotations", "invoices", "receipts"])


class MemoryDef(BaseModel):
    window: int = Field(default=15, ge=1)
    entities: EntityMemoryDef = Field(default_factory=EntityMemoryDef)


class JobTypeDef(BaseModel):
    id: str                                   # stored on the job record, e.g. "DESIGN"
    label: str
    prefix: str                               # first job-number segment, e.g. "JCP"
    keywords: List[str] = Field(default_factory=list)

    @field_validator("id", "prefix")
    @classmethod
    def _upper(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("job type id / prefix must not be empty")
        return v


class JobTypesDef(BaseModel):
    number_format: str = "{prefix}-{yy}-{seq:02d}-{item}"
    default: Optional[str] = None
    types: List[JobTypeDef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _checks(self) -> "JobTypesDef":
        for name in ("{prefix}", "{yy}", "{seq", "{item"):
            if name not in self.number_format:
                raise ValueError(f"job_types.number_format must contain {name}...")
        for attr in ("id", "prefix"):
            values = [getattr(t, attr) for t in self.types]
            dupes = {v for v in values if values.count(v) > 1}
            if dupes:
                raise ValueError(f"duplicate job type {attr}s: {sorted(dupes)}")
        if self.default:
            self.default = self.default.strip().upper()
            if self.default not in {t.id for t in self.types}:
                raise ValueError(f"job_types.default '{self.default}' is not a defined type")
        return self


class QuotationNumberingDef(BaseModel):
    format: str = "Q-{job_no}"
    one_per_job: bool = True
    on_existing: str = "Job {job_no} already has quotation {quo_no}. Offer to update it instead."

    @field_validator("format")
    @classmethod
    def _needs_job_no(cls, v: str) -> str:
        if "{job_no}" not in v:
            raise ValueError("numbering.quotation.format must contain {job_no}")
        return v


class NumberingDef(BaseModel):
    quotation: QuotationNumberingDef = Field(default_factory=QuotationNumberingDef)


class DerivedBoolFieldDef(BaseModel):
    """A quotation field computed by the app (omni-staged.yaml -> quotation_fields)."""
    type: Literal["bool"] = "bool"
    source: Literal["signature"] = "signature"
    signature_field_match: str = "company"
    # Status the quotation moves to when signed; None = signing doesn't change the status
    # (our signature only sets `signed`; ACCEPTED means the CLIENT signed back).
    on_true_status: Optional[str] = None
    on_false_status: Optional[str] = None

    @field_validator("signature_field_match")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("quotation_fields.signed.signature_field_match must not be empty")
        return v.strip().lower()

    @field_validator("on_true_status", "on_false_status")
    @classmethod
    def _upper(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v and v.strip() else None


class QuotationFieldsDef(BaseModel):
    signed: DerivedBoolFieldDef = Field(default_factory=DerivedBoolFieldDef)


class OmniConfig(BaseModel):
    app: str = "omni"
    version: int = 1
    debug: DebugDef = Field(default_factory=DebugDef)
    fallback: FallbackDef
    memory: MemoryDef = Field(default_factory=MemoryDef)
    numbering: NumberingDef = Field(default_factory=NumberingDef)
    quotation_fields: QuotationFieldsDef = Field(default_factory=QuotationFieldsDef)
    job_types: JobTypesDef = Field(default_factory=JobTypesDef)
    languages: LanguagesDef = Field(default_factory=LanguagesDef)
    progress: ProgressDef = Field(default_factory=ProgressDef)
    step_types: StepTypesDef = Field(default_factory=StepTypesDef)
    intents: List[IntentDef] = Field(default_factory=list)
    entities: Dict[str, EntityDef] = Field(default_factory=dict)
    field_labels: Dict[str, FieldLabelDef] = Field(default_factory=dict)
    missing_details: MissingDetailsDef = Field(default_factory=MissingDetailsDef)
    # How records are named in anything the user reads — appended to every user_facing prompt.
    display_rules: str = ""
    # What is drawn under a reply (metric / breakdown / list / document) — read by report_engine.
    cards: Dict[str, Any] = Field(default_factory=dict)
    # One payment deadline rule for client invoices and vendor bills (finance_agent/services/payment_terms.py).
    payment_terms: Dict[str, Any] = Field(default_factory=dict)
    # The 工作 tab: stage labels, follow-up threshold, groups (finance_agent/services/job_stage.py).
    jobs_page: Dict[str, Any] = Field(default_factory=dict)
    # The Insight Agent: which lens a report gets, signal thresholds, playbooks (finance_agent/insight/).
    insights: Dict[str, Any] = Field(default_factory=dict)
    workflows: List[WorkflowDef] = Field(default_factory=list)
    prompts: Dict[str, PromptDef] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _cross_checks(self) -> "OmniConfig":
        ids = [w.intent.id for w in self.workflows]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate workflow ids: {sorted(dupes)}")
        unknown = {n for w in self.workflows for n in w.needs if n not in self.entities}
        if unknown:
            raise ValueError(f"workflow needs reference undefined entities: {sorted(unknown)}")
        return self


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def _config_path() -> Path:
    override = os.getenv("OMNI_PROMPTS_FILE")
    return Path(override) if override else DEFAULT_PROMPTS_FILE


@lru_cache(maxsize=1)
def load_config() -> OmniConfig:
    path = _config_path()
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        return OmniConfig.model_validate(raw)
    except Exception as exc:
        raise ValueError(f"Invalid config {path}: {exc}") from exc


def reload_config() -> OmniConfig:
    """Drop the cache and re-read the YAML (e.g. after editing it while running)."""
    load_config.cache_clear()
    return load_config()


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

def get_prompt(key: str, **variables: object) -> str:
    """Render prompt ``key``; the given variables must match the declared ones exactly."""
    prompts = load_config().prompts
    if key not in prompts:
        raise KeyError(f"Prompt '{key}' not found in {_config_path()}")
    entry = prompts[key]
    declared, given = set(entry.variables), set(variables)
    if declared != given:
        raise ValueError(
            f"Prompt '{key}' variables mismatch: missing={sorted(declared - given)} "
            f"unexpected={sorted(given - declared)}"
        )
    text = entry.template
    if entry.variables:
        pattern = re.compile(r"\{(" + "|".join(map(re.escape, entry.variables)) + r")\}")
        text = pattern.sub(lambda m: str(variables[m.group(1)]), text)
    rules = load_config().display_rules.strip()
    return f"{text}\n\n{rules}" if entry.user_facing and rules else text


# ---------------------------------------------------------------------------
# Intents / workflows / entities
# ---------------------------------------------------------------------------

def _intent_line(intent: IntentDef) -> str:
    line = f'"{intent.id}": {intent.description.strip()}'
    if intent.examples:
        line += " (e.g., " + ", ".join(f'"{e}"' for e in intent.examples) + ")"
    return line


def _indent_rest(text: str, indent: str) -> str:
    return text.replace("\n", "\n" + indent)


def render_core_intents(indent: str = "    ") -> str:
    """Numbered ALLOWED INTENTS list for the top-level router prompt."""
    lines = [f"{i}. {_intent_line(it)}" for i, it in enumerate(load_config().intents, 1)]
    return _indent_rest("\n".join(lines), indent)


def render_workflow_intents(indent: str = "    ") -> str:
    """Bullet list of finance workflow ids for the finance intent prompt."""
    lines = []
    for wf in load_config().workflows:
        it = wf.intent
        line = f'- "{it.id}" ({it.label}): {it.description.strip()}'
        if it.examples:
            line += " (e.g., " + ", ".join(f'"{e}"' for e in it.examples) + ")"
        lines.append(line)
    return _indent_rest("\n".join(lines), indent)


def workflow_ids() -> List[str]:
    return [w.intent.id for w in load_config().workflows]


def required_fields_map() -> Dict[str, List[str]]:
    return {w.intent.id: list(w.needs) for w in load_config().workflows}


def doc_type_map() -> Dict[str, str]:
    return {w.intent.id: w.doc_type for w in load_config().workflows if w.doc_type}


def entity_instructions() -> Dict[str, str]:
    return {k: e.description for k, e in load_config().entities.items()}


def entity_display_names() -> Dict[str, str]:
    """English plain label per entity key."""
    return {k: e.label["english"] for k, e in load_config().entities.items()}


def field_label(key: str, language: Optional[str] = None, with_example: bool = False) -> Optional[str]:
    """Plain words for a field in `language` (falls back to English): an entity's
    label, else a template field's (`field_labels`); None if neither defines it.
    With `with_example`, appends "(e.g. ...)" when an example is set."""
    cfg = load_config()
    entity = cfg.entities.get(key) or cfg.field_labels.get(key)
    if entity is None:
        return None
    text = entity.label.get(language or "") or entity.label["english"]
    if with_example and entity.example:
        if (language or "").endswith("chinese"):
            text = f"{text}（例如：{entity.example}）"
        else:
            text = f"{text} (e.g. {entity.example})"
    return text


def missing_details_text(language: Optional[str] = None) -> tuple[str, str]:
    """(separator, fallback question template) for `language`, English if absent."""
    md = load_config().missing_details
    sep = md.separator.get(language or "") or md.separator.get("english", ", ")
    question = md.fallback.get(language or "") or md.fallback["english"]
    return sep, question


def fallback_message(language: Optional[str] = None) -> str:
    """The fixed fallback reply, in `language` when a translation exists."""
    fb = load_config().fallback
    return fb.translations.get(language or "", fb.message)


def languages() -> LanguagesDef:
    return load_config().languages


def memory_window() -> int:
    return load_config().memory.window


def entity_memory() -> EntityMemoryDef:
    return load_config().memory.entities


def quotation_numbering() -> QuotationNumberingDef:
    return load_config().numbering.quotation


def quotation_signed_rule() -> DerivedBoolFieldDef:
    """omni-staged.yaml -> quotation_fields.signed."""
    return load_config().quotation_fields.signed


def job_types() -> JobTypesDef:
    return load_config().job_types


def job_type_ids() -> List[str]:
    return [t.id for t in load_config().job_types.types]


def find_job_type(value: Optional[str]) -> Optional[JobTypeDef]:
    """Job type by id, label or prefix (case-insensitive), e.g. "design", "JICP"."""
    v = (value or "").strip().upper()
    if not v:
        return None
    for t in load_config().job_types.types:
        if v in (t.id, t.prefix, t.label.upper()):
            return t
    return None


def classify_job_type(title: Optional[str], suggested: Optional[str] = None) -> Optional[JobTypeDef]:
    """Job type for a job title: first type (YAML order) with a keyword in the
    title wins; otherwise the suggested type (e.g. the LLM's pick); otherwise
    `job_types.default`. Keyword matching is case-insensitive."""
    cfg = load_config().job_types
    text = (title or "").lower()
    if text:
        for t in cfg.types:
            if any(k.lower() in text for k in t.keywords):
                return t
    return find_job_type(suggested) or find_job_type(cfg.default)


def render_job_type_rules(indent: str = "    ") -> str:
    """Keyword rules for the job-info extraction prompt (one line per type)."""
    cfg = load_config().job_types
    lines = [f'- Label "{t.id}" if the project involves: {", ".join(t.keywords)}' for t in cfg.types]
    if cfg.default:
        lines.append(f'- If none of these match but a description is given, use "{cfg.default}".')
    return _indent_rest("\n".join(lines), indent)


def render_job_types_summary() -> str:
    """One line per type for the job agent: id, label, prefix."""
    cfg = load_config().job_types
    lines = ["[JOB TYPES] Pick job_type from the job title by these keywords (first match in this order wins):"]
    lines += [f"- {t.id} ({t.label}, prefix {t.prefix}): {', '.join(t.keywords)}" for t in cfg.types]
    if cfg.default:
        lines.append(f"- No keyword matches: {cfg.default}")
    lines.append(
        f"Job numbers look like {cfg.number_format}. Use create_job_number_tool with the "
        "job_type id — it applies the prefix and the running sequence; never invent a job number."
    )
    return "\n".join(lines)


def first_step_label() -> str:
    return load_config().progress.first_step


def step_label(event: str, workflow_ids: List[str] | None = None) -> Optional[str]:
    """Label for a progress event: the active workflows' steps first, then shared ones."""
    cfg = load_config()
    active = set(workflow_ids or [])
    for wf in cfg.workflows:
        if wf.intent.id in active:
            for step in wf.steps:
                if event in step.trigger:
                    return step.label
    for step in cfg.progress.steps:
        if event in step.trigger:
            return step.label
    return None


def report_config() -> Dict[str, Any]:
    """The `report:` section of the report:query workflow (omni-staged.yaml)."""
    for wf in load_config().workflows:
        if wf.intent.id == "report:query" and wf.report:
            return wf.report
    return {}


def payment_terms_config() -> Dict[str, Any]:
    """The top-level `payment_terms:` section (default days to pay + the reply line that states it)."""
    return load_config().payment_terms


def jobs_page_config() -> Dict[str, Any]:
    """The top-level `jobs_page:` section (job stages, follow-up rule, list groups)."""
    return load_config().jobs_page


def cards_config() -> Dict[str, Any]:
    """The top-level `cards:` section (which card a reply gets, and what goes on it)."""
    return load_config().cards


def insights_config() -> Dict[str, Any]:
    """The top-level `insights:` section (Insight Agent lenses, thresholds, playbooks, action labels)."""
    return load_config().insights


def workflow_actions(workflow_id: str, empty: bool = False) -> List[ActionDef]:
    """Action chips configured for a workflow's numbered list (may be empty).
    `empty=True` returns the chips for a list with no items (`empty_actions`)."""
    for wf in load_config().workflows:
        if wf.intent.id == workflow_id:
            return list(wf.empty_actions if empty else wf.actions)
    return []


def step_display(event: str, label: str) -> Dict[str, str]:
    """Kind, icon and display text for a step (omni-staged.yaml `step_types`)."""
    cfg = load_config().step_types
    tool = event.split(":", 1)[1] if event.startswith("tool:") else ""
    chosen: Optional[StepTypeDef] = None
    for t in cfg.types:
        if any(fnmatch.fnmatchcase(event, g) for g in t.match_triggers) or any(
            re.search(rx, label, re.IGNORECASE) for rx in t.match_labels
        ):
            chosen = t
            break
    if chosen is None:
        chosen = next((t for t in cfg.types if t.type == cfg.default), None)
    if chosen is None:
        return {"kind": cfg.default, "icon": "dot", "label": label}
    text = chosen.text.format(label=label, tool=tool or label, event=event) if chosen.text else label
    return {"kind": chosen.type, "icon": chosen.icon, "label": text}


# ---------------------------------------------------------------------------
# Debug trace
# ---------------------------------------------------------------------------

def trace(stage: str, **fields: object) -> None:
    """One greppable line per routing decision, when debug.trace is on.

    Example:  [trace] finance.intent  asked=['job:list'] supported=[] -> fallback
    """
    try:
        enabled = load_config().debug.trace
    except Exception:
        enabled = False
    if not enabled:
        return
    parts = " ".join(f"{k}={v!r}" for k, v in fields.items())
    print(f"[trace] {stage:<16} {parts}", flush=True)
