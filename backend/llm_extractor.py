from __future__ import annotations

import json
import re
from typing import Any

from backend.config import GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL
from backend.groq_client import groq_extract_json

DEPARTMENTS = ["Engineering", "Design", "Marketing", "Sales", "Finance", "Operations", "HR"]
KNOWN_VENDORS = [
    "Apple", "Dell", "Lenovo", "HP", "CDW", "B&H", "Microsoft", "Amazon Business",
    "Figma", "JetBrains", "Adobe", "GitHub", "Notion", "Linear", "Datadog",
    "TechBazaar Reseller", "CloudPulse Analytics", "PrintFast Supplies", "QuickTech",
]


def _extract_json_block(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(raw[start : end + 1])
    return json.loads(raw)


def _fallback_parse(text: str, workflow: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministic regex/NLP extractor used when GEMINI_API_KEY is unset or unavailable."""
    out: dict[str, Any] = dict(existing or {})
    t = text.strip()
    tl = t.lower()

    # Currency & Amount (supports ₹ / Rs. / INR and $ / USD, detects negative/invalid amounts!)
    negative_match = re.search(r"(?:₹|rs\.?|inr|\$)\s*-\s*\d+|-\s*(?:₹|rs\.?|inr|\$)\s*\d+|-\s*\d{2,}\s*(?:inr|usd|rupees?|dollars?)", tl)
    inr_k = re.search(r"(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)\s*k\b", tl)
    inr_m = re.search(r"(?:₹|rs\.?|inr)\s*(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)", tl)
    inr_word = re.search(r"\b(\d{1,3}(?:,\d{2,3})+|\d{3,8})(?:\.\d{1,2})?\s*(?:inr|rupees?|rs\.?)\b", tl)
    amt_k = re.search(r"\$\s*(\d+(?:\.\d+)?)\s*k\b", tl)
    amt_m = re.search(r"\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)", t)
    amt_word = re.search(r"\b(\d{1,3}(?:,\d{3})+|\d{3,6})(?:\.\d{1,2})?\s*(?:usd|dollars?)\b", tl)
    zero_amt = re.search(r"(?:₹|rs\.?|inr|\$)\s*0+(?:\.0+)?\b", tl)

    if negative_match or zero_amt:
        out["amount"] = -1.0 if negative_match else 0.0
        out["invalid_amount"] = True
    elif inr_k:
        out["amount"] = round(float(inr_k.group(1)) * 1000, 2)
        out["currency"] = "INR"
    elif inr_m:
        out["amount"] = float(inr_m.group(1).replace(",", ""))
        out["currency"] = "INR"
    elif inr_word:
        out["amount"] = float(inr_word.group(1).replace(",", ""))
        out["currency"] = "INR"
    elif amt_k:
        out["amount"] = round(float(amt_k.group(1)) * 1000, 2)
        out["currency"] = out.get("currency") or "USD"
    elif amt_m:
        out["amount"] = float(amt_m.group(1).replace(",", ""))
        out["currency"] = out.get("currency") or "USD"
    elif amt_word:
        out["amount"] = float(amt_word.group(1).replace(",", ""))
        out["currency"] = out.get("currency") or "USD"

    # Request Category & Default Urgency/Currency hints
    if workflow["id"] == "vendor_onboarding":
        out["request_category"] = "Vendor Onboarding"
    elif any(w in tl for w in ("license", "seat", "figma", "jetbrains", "adobe", "saas", "software", "subscription")):
        out["request_category"] = "Software License"
    else:
        out["request_category"] = out.get("request_category") or "Hardware Procurement"

    # Explicit Employee ID extraction (e.g., EMP-1042)
    emp_id_m = re.search(r"\b(EMP-\d{3,5})\b", t, re.I)
    if emp_id_m:
        out["employee_id"] = emp_id_m.group(1).upper()

    # Urgency
    if any(w in tl for w in ("critical", "emergency", "p0", "blocker", "immediately", "outage")):
        out["urgency"] = "critical"
    elif any(w in tl for w in ("urgent", "urgently", "asap", "high urgency", "high priority", "rush", "today", "tomorrow", "died", "crashing")):
        out["urgency"] = "high"
    elif any(w in tl for w in ("low urgency", "low priority", "no rush", "whenever", "next quarter")):
        out["urgency"] = "low"
    elif any(w in tl for w in ("medium", "normal", "standard")):
        out["urgency"] = "medium"

    # Match known department names AND phrases like "development work" -> Engineering
    for dept in DEPARTMENTS:
        if re.search(rf"\b{re.escape(dept.lower())}\b", tl):
            out["department"] = dept
            break
    if not out.get("department"):
        if any(w in tl for w in ("eng ", "developer", "development", "backend", "frontend", "ml ", "devops", "software")):
            out["department"] = "Engineering"
        elif any(w in tl for w in ("ux", "ui ", "product design", "figma")):
            out["department"] = "Design"
        elif any(w in tl for w in ("campaign", "brand", "seo", "growth")):
            out["department"] = "Marketing"

    # Vendor
    for v in KNOWN_VENDORS:
        if v.lower() in tl:
            out["vendor"] = v
            break
    if not out.get("vendor"):
        vm = re.search(r"\b(?:from|onboard|vendor:?|add)\s+([A-Z][A-Za-z0-9&\-]+(?:\s+[A-Z][A-Za-z0-9&\-]+){0,2})", t)
        if vm:
            cand = vm.group(1).strip()
            if cand.lower() not in {"engineering", "marketing", "design", "sales", "finance", "operations", "hr", "a", "new", "urgent"}:
                out["vendor"] = cand

    # Requester
    rm = re.search(
        r"(?i:\b(?:requester|requested by|name|sponsor|i am|i'm|this is))[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
        t,
    )
    if rm:
        out["requester"] = rm.group(1).strip()

    # Data access level (for vendor_onboarding)
    if "confidential" in tl or "pii" in tl or "restricted" in tl:
        out["data_access_level"] = "confidential"
    elif "public" in tl:
        out["data_access_level"] = "public"
    elif "internal" in tl:
        out["data_access_level"] = "internal"

    # Item
    if not out.get("item"):
        if workflow["id"] == "vendor_onboarding":
            if "analytics" in tl or "telemetry" in tl or "saas" in tl:
                out["item"] = "SaaS Analytics Platform"
            elif "print" in tl or "collateral" in tl or "supplies" in tl:
                out["item"] = "Marketing Print & Supplies"
            else:
                sm = re.search(r"(?:for|providing|service:?)\s+([A-Za-z0-9\s\-]{4,40})", t, re.I)
                if sm:
                    out["item"] = sm.group(1).strip().rstrip(".,;")
        else:
            item_patterns = [
                r"(MacBook\s+(?:Pro|Air)(?:\s+\d{2}(?:[- ]inch)?)?(?:\s+M\d(?:\s+(?:Pro|Max|Ultra))?)?)",
                r"(Dell\s+(?:XPS|Latitude|Precision)(?:\s+[A-Za-z0-9]+){0,3})",
                r"(ThinkPad\s+[A-Za-z0-9]+(?:\s+[A-Za-z0-9]+){0,3})",
                r"(HP\s+(?:Spectre|EliteBook|ZBook)(?:\s+[A-Za-z0-9]+){0,3})",
                r"(custom\s+(?:ML\s+)?workstation)",
                r"(Surface\s+(?:Laptop|Studio|Pro)(?:\s+[A-Za-z0-9]+){0,2})",
                r"(\d+\s+(?:Figma|JetBrains|Adobe|GitHub|Notion|Linear|Datadog)[^,\.\-—]{0,30}(?:seats?|licenses?))",
                r"((?:Figma|JetBrains|Adobe|GitHub|Notion|Linear|Datadog)[^,\.\-—]{0,30}(?:license|subscription|plan|seats?))",
            ]
            for pat in item_patterns:
                im = re.search(pat, t, re.I)
                if im:
                    out["item"] = im.group(1).strip()
                    break
            if not out.get("item") and ("laptop" in tl or "workstation" in tl):
                if re.search(r"(replacement\s+laptop|new\s+laptop|macbook|xps|thinkpad|m\d\s*(?:pro|max)?|\d{2}[- ]inch)", tl) and len(t.split()) >= 10:
                    out["item"] = "Replacement Laptop" if "replacement" in tl else "Laptop"

    # Default vendor inference from Apple/Dell/Lenovo/HP item names
    if workflow["id"] == "procurement" and not out.get("vendor") and out.get("item"):
        il = out["item"].lower()
        if "macbook" in il:
            out["vendor"] = "Apple"
        elif "dell" in il:
            out["vendor"] = "Dell"
        elif "thinkpad" in il:
            out["vendor"] = "Lenovo"
        elif "hp " in il:
            out["vendor"] = "HP"
        elif "surface" in il:
            out["vendor"] = "Microsoft"

    # Justification
    if not out.get("justification"):
        jm_strong = re.search(r"(?:because|since|due to|—)\s*([^.]{10,140})", t, re.I)
        if jm_strong:
            out["justification"] = jm_strong.group(1).strip()
        else:
            # Look for a descriptive sentence explaining the business need
            sentences = [s.strip() for s in re.split(r"[.!?]+", t) if len(s.strip().split()) >= 4]
            for s in sentences:
                sl = s.lower()
                if sl.startswith("requester") or sl.startswith("name:"):
                    continue
                if any(
                    w in sl
                    for w in (
                        "replac", "aging", "broken", "failed", "died", "crash", "launch",
                        "onboarding", "benchmark", "campaign", "telemetry", "needed for",
                        "upgrade", "collateral", "roadmap", "project", "development work",
                    )
                ):
                    out["justification"] = s
                    break
            if not out.get("justification"):
                jm_for = re.search(r"\bfor\s+([A-Za-z][^.]{10,120})", t, re.I)
                if jm_for and not re.match(r"^(engineering|design|marketing|sales|finance|operations|hr)\.?$", jm_for.group(1).strip(), re.I):
                    out["justification"] = jm_for.group(1).strip()

    return out


def _gemini_extract(text: str, workflow: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if not GEMINI_API_KEY:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=12000),
        )
        req_fields = workflow.get("required_fields", [])
        opt_fields = workflow.get("optional_fields", [])
        schema_lines = [
            f"- {f['name']} ({f['type']}): {f.get('hint', f['label'])}"
            + (f" Allowed values: {f['values']}" if f.get("values") else "")
            for f in req_fields + opt_fields
        ]
        existing_block = json.dumps(existing or {}, indent=2)
        prompt = f"""You are FlowSense's structured request extractor for the "{workflow['name']}" workflow.

Extract JSON fields from the user's message. Merge with any previously known fields below (do not erase known fields unless the user corrects them). Leave genuinely unknown fields as null (do NOT invent prices, names, or justifications).

Previously known fields:
{existing_block}

Target fields:
{chr(10).join(schema_lines)}

Return ONLY valid JSON with those exact field keys plus:
- "missing_fields": array of required field names still null/empty
- "follow_up_question": concise, natural single question asking for any missing fields (or null if none missing)

Required field names: {[f['name'] for f in req_fields]}

User message:
\"\"\"{text}\"\"\"
"""
        interaction = client.interactions.create(
            model=GEMINI_MODEL,
            input=prompt,
        )
        parsed = _extract_json_block(interaction.output_text or "{}")
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _build_follow_up(missing_fields: list[str], workflow: dict[str, Any]) -> str:
    field_map = {f["name"]: f for f in workflow.get("required_fields", [])}
    if not missing_fields:
        return ""
    if len(missing_fields) == 1:
        f = field_map.get(missing_fields[0], {})
        return f.get("follow_up", f"Could you provide {missing_fields[0]}?")
    labels = [field_map.get(m, {}).get("label", m) for m in missing_fields]
    if len(labels) == 2:
        joined = f"{labels[0]} and {labels[1]}"
    else:
        joined = ", ".join(labels[:-1]) + f", and {labels[-1]}"
    return f"To route this request correctly, please share the missing details: {joined}."


def _groq_extract(text: str, workflow: dict[str, Any], existing: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    if not GROQ_API_KEY:
        return None, "GROQ_API_KEY not configured"
    req_fields = workflow.get("required_fields", [])
    opt_fields = workflow.get("optional_fields", [])
    schema_lines = [
        f"- {f['name']} ({f['type']}): {f.get('hint', f['label'])}"
        + (f" Allowed values: {f['values']}" if f.get("values") else "")
        for f in req_fields + opt_fields
    ]
    sys_prompt = (
        "You are NEXORA AI's structured request extractor. "
        "Return ONLY a single valid JSON object. Never invent prices, names, IDs, or justifications that are not present in the user message or previously known fields."
    )
    user_prompt = f"""Workflow: {workflow['name']}
Previously known fields:
{json.dumps(existing or {}, indent=2)}

Target fields:
{chr(10).join(schema_lines)}
- currency: "INR" if ₹/Rs/INR mentioned, else "USD"
- employee_id: string like EMP-1042 if mentioned, else null
- intent: e.g. "procurement_request" or "vendor_onboarding"
- request_category: e.g. "Hardware Procurement", "Software License", "Vendor Onboarding"
- confidence: number between 0 and 1
- missing_fields: array of required field names still null/empty
- follow_up_question: concise single question asking for missing fields (or null if complete)

Required field names: {[f['name'] for f in req_fields]}
Remember: if a price is negative or zero, set amount to null and note invalid_amount: true.

User message:
\"\"\"{text}\"\"\"
"""
    parsed, err = groq_extract_json(sys_prompt, user_prompt)
    if parsed and parsed.get("currency"):
        cur = str(parsed["currency"]).strip().upper()
        if "₹" in cur or "RS" in cur or "INR" in cur or "RUPEE" in cur:
            parsed["currency"] = "INR"
        elif "$" in cur or "USD" in cur or "DOLLAR" in cur:
            parsed["currency"] = "USD"
    return parsed, err


def extract_request_fields(
    text: str,
    workflow: dict[str, Any],
    existing: dict[str, Any] | None = None,
    overrides: dict[str, Any] | None = None,
    disable_llm: bool = False,
) -> dict[str, Any]:
    """Extract structured JSON using Groq (primary) -> Gemini (secondary) -> Local Rule-Based NLP."""
    merged_seed = dict(existing or {})
    mode = "fallback-nlp"
    llm_error: str | None = None

    llm_data = None
    if not disable_llm:
        llm_data, llm_error = _groq_extract(text, workflow, existing=merged_seed)
        if llm_data is not None:
            mode = f"groq:{GROQ_MODEL}"
        else:
            gem = _gemini_extract(text, workflow, existing=merged_seed)
            if gem is not None:
                llm_data = gem
                mode = f"gemini:{GEMINI_MODEL}"

    if llm_data is not None:
        extracted = dict(merged_seed)
        for k, v in llm_data.items():
            if k in ("missing_fields", "follow_up_question"):
                continue
            if v is not None and v != "":
                extracted[k] = v
        # Normalize synonym keys from LLM responses
        if not extracted.get("requester") and extracted.get("employee_name"):
            extracted["requester"] = extracted["employee_name"]
        if not extracted.get("justification") and extracted.get("reason"):
            extracted["justification"] = extracted["reason"]
        if not extracted.get("urgency") and extracted.get("priority"):
            extracted["urgency"] = extracted["priority"]
        llm_followup = llm_data.get("follow_up_question")
    else:
        extracted = _fallback_parse(text, workflow, existing=merged_seed)
        llm_followup = None

    # Apply explicit user overrides (e.g., from quick form corrections)
    if overrides:
        for k, v in overrides.items():
            if v is not None and str(v).strip() != "":
                extracted[k] = v

    # Normalize amount & detect invalid/negative values
    invalid_amount = bool(extracted.pop("invalid_amount", False))
    if extracted.get("amount") is not None:
        try:
            amt_val = round(float(str(extracted["amount"]).replace(",", "").replace("$", "").replace("₹", "")), 2)
            if amt_val <= 0:
                invalid_amount = True
                extracted["amount"] = None
            else:
                extracted["amount"] = amt_val
        except Exception:
            invalid_amount = True
            extracted["amount"] = None

    # Enrich with Employee Directory if requester is known
    from backend.employee_directory import lookup_employee

    emp = lookup_employee(extracted.get("requester"))
    if emp:
        extracted.setdefault("employee_id", emp["employee_id"])
        extracted.setdefault("department", emp["department"])

    # Compute required_approval_level summary
    amt_for_level = float(extracted.get("amount") or 0.0)
    if workflow["id"] == "vendor_onboarding":
        extracted["required_approval_level"] = "InfoSec + Legal + Finance" if amt_for_level >= 5000 else "InfoSec + Finance"
    elif amt_for_level >= 10000:
        extracted["required_approval_level"] = "Manager + IT + Finance + CFO"
    elif amt_for_level >= 3000:
        extracted["required_approval_level"] = "Manager + IT + Finance"
    elif amt_for_level >= 1000:
        extracted["required_approval_level"] = "Manager + IT"
    elif amt_for_level > 0:
        extracted["required_approval_level"] = "Manager"

    if not extracted.get("currency"):
        extracted["currency"] = "USD"

    if extracted.get("urgency"):
        u = str(extracted["urgency"]).strip().lower()
        if u in ("low", "medium", "high", "critical"):
            extracted["urgency"] = u
        elif "crit" in u:
            extracted["urgency"] = "critical"
        elif "high" in u or "urg" in u:
            extracted["urgency"] = "high"
        else:
            extracted["urgency"] = "medium"

    if extracted.get("department"):
        for d in DEPARTMENTS:
            if d.lower() == str(extracted["department"]).strip().lower():
                extracted["department"] = d
                break

    # Apply optional defaults only when field is optional
    for opt in workflow.get("optional_fields", []):
        name = opt["name"]
        if not extracted.get(name) and opt.get("default") is not None:
            # Don't hide vendor on procurement if user didn't mention one — keep Apple default only when complete
            if name != "vendor":
                extracted[name] = opt["default"]

    # Deterministic missing_fields check against workflow config
    missing_fields: list[str] = []
    for rf in workflow.get("required_fields", []):
        val = extracted.get(rf["name"])
        if val is None or (isinstance(val, str) and not val.strip()):
            missing_fields.append(rf["name"])

    # Build clean normalized response dictionary
    follow_up = None
    if invalid_amount:
        follow_up = "The purchase amount looks invalid (must be a positive number). What is the valid estimated amount?"
    elif missing_fields:
        follow_up = llm_followup if (llm_followup and isinstance(llm_followup, str)) else _build_follow_up(missing_fields, workflow)

    # Default vendor for procurement once required fields are satisfied
    if not missing_fields and workflow["id"] == "procurement" and not extracted.get("vendor"):
        extracted["vendor"] = "Apple"

    return {
        "extracted": extracted,
        "missing_fields": missing_fields,
        "invalid_amount": invalid_amount,
        "follow_up_question": follow_up,
        "extraction_mode": mode,
    }
