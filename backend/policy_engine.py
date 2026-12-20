from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from backend.config import GEMINI_API_KEY, GEMINI_EMBED_MODEL, POLICIES_DIR
from backend.database import db_session, utc_now_iso

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "is", "it", "of", "on", "or", "that", "the", "to", "with", "will", "this",
    "must", "may", "can", "all", "any", "if", "when", "than", "their", "into",
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9%$-]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class PolicyEngine:
    def __init__(self, policies_dir: Path | None = None):
        self.policies_dir = policies_dir or POLICIES_DIR
        self.policies: list[dict[str, Any]] = []
        self.clauses: list[dict[str, Any]] = []
        self.idf: dict[str, float] = {}
        self.department_budgets: dict[str, dict[str, float]] = {}
        self.approved_vendors: list[str] = []
        self._mem_embed_cache: dict[str, list[float]] = {}
        self._embed_disabled = False
        self.reload()

    def reload(self) -> None:
        self.policies = []
        self.clauses = []
        self.department_budgets = {}
        self.approved_vendors = []

        if not self.policies_dir.exists():
            return

        for path in sorted(self.policies_dir.glob("*.json")):
            with path.open("r", encoding="utf-8") as fh:
                policy = json.load(fh)
            policy["_source_file"] = path.name
            self.policies.append(policy)

            if "department_budgets" in policy:
                self.department_budgets = policy["department_budgets"]
            if "approved_vendors" in policy:
                self.approved_vendors = policy["approved_vendors"]

            for clause in policy.get("clauses", []):
                doc_text = " ".join(
                    [
                        policy.get("policy_id", ""),
                        policy.get("title", ""),
                        policy.get("category", ""),
                        clause.get("clause_id", ""),
                        clause.get("title", ""),
                        clause.get("text", ""),
                        " ".join(clause.get("keywords", [])),
                    ]
                )
                self.clauses.append(
                    {
                        "policy_id": policy["policy_id"],
                        "policy_title": policy["title"],
                        "category": policy.get("category", "general"),
                        "workflows": policy.get("workflows", []),
                        "owner": policy.get("owner", "Compliance"),
                        "clause_id": clause["clause_id"],
                        "title": clause["title"],
                        "text": clause["text"],
                        "keywords": clause.get("keywords", []),
                        "condition": clause.get("condition", {"field": "always", "op": "always", "value": True}),
                        "action": clause.get("action", ""),
                        "severity": clause.get("severity", "info"),
                        "effects": clause.get("effects", {}),
                        "_tokens": _tokenize(doc_text),
                        "_doc_text": doc_text,
                    }
                )

        # Compute IDF for keyword/TF-IDF RAG fallback
        n_docs = max(len(self.clauses), 1)
        df: Counter[str] = Counter()
        for c in self.clauses:
            for tok in set(c["_tokens"]):
                df[tok] += 1
        self.idf = {tok: math.log((n_docs + 1) / (freq + 1)) + 1.0 for tok, freq in df.items()}

    def _get_gemini_embedding(self, text: str, cache_key: str | None = None) -> list[float] | None:
        if not GEMINI_API_KEY or self._embed_disabled:
            return None
        if cache_key and cache_key in self._mem_embed_cache:
            return self._mem_embed_cache[cache_key]
        if cache_key:
            try:
                with db_session() as conn:
                    row = conn.execute(
                        "SELECT vector_json FROM embedding_cache WHERE cache_key = ? AND model = ?",
                        (cache_key, GEMINI_EMBED_MODEL),
                    ).fetchone()
                    if row:
                        vec = json.loads(row["vector_json"])
                        self._mem_embed_cache[cache_key] = vec
                        return vec
            except Exception:
                pass
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=GEMINI_API_KEY,
                http_options=types.HttpOptions(timeout=5000),
            )
            resp = client.models.embed_content(model=GEMINI_EMBED_MODEL, contents=text)
            vec = list(resp.embeddings[0].values)
            if cache_key:
                self._mem_embed_cache[cache_key] = vec
            return vec
        except Exception:
            # Avoid repeatedly hanging on quota/timeout during a single run
            self._embed_disabled = True
            return None

    def retrieve(
        self,
        query: str,
        workflow_id: str | None = None,
        top_k: int = 8,
        use_embeddings: bool = True,
    ) -> list[dict[str, Any]]:
        q_tokens = _tokenize(query)
        q_counts = Counter(q_tokens)

        candidates = [
            c for c in self.clauses if not workflow_id or not c["workflows"] or workflow_id in c["workflows"]
        ]

        q_vec = self._get_gemini_embedding(query) if (use_embeddings and GEMINI_API_KEY) else None
        method = "gemini_embeddings+bm25" if q_vec is not None else "keyword_tfidf"

        scored: list[tuple[float, dict[str, Any]]] = []
        for c in candidates:
            c_counts = Counter(c["_tokens"])
            doc_len = max(len(c["_tokens"]), 1)
            tfidf_score = 0.0
            for tok, qf in q_counts.items():
                if tok in c_counts:
                    tf = c_counts[tok] / doc_len
                    tfidf_score += (1.0 + math.log(qf)) * tf * self.idf.get(tok, 1.0)
            # Phrase boost for keywords
            q_lower = query.lower()
            kw_hits = sum(1 for kw in c["keywords"] if kw.lower() in q_lower)
            keyword_score = tfidf_score * 8.0 + kw_hits * 0.25

            if q_vec is not None:
                c_vec = self._get_gemini_embedding(c["_doc_text"], cache_key=f"clause:{c['clause_id']}")
                emb_score = _cosine(q_vec, c_vec) if c_vec else 0.0
                final_score = 0.65 * emb_score + 0.35 * min(keyword_score, 1.0)
            else:
                final_score = keyword_score

            scored.append((round(float(final_score), 4), c))

        scored.sort(key=lambda item: item[0], reverse=True)
        results: list[dict[str, Any]] = []
        for score, c in scored[:top_k]:
            results.append(
                {
                    "policy_id": c["policy_id"],
                    "policy_title": c["policy_title"],
                    "category": c["category"],
                    "owner": c["owner"],
                    "clause_id": c["clause_id"],
                    "title": c["title"],
                    "text": c["text"],
                    "action": c["action"],
                    "severity": c["severity"],
                    "score": score,
                    "retrieval_method": method,
                }
            )
        return results

    def get_budget_status(self, department: str, amount: float = 0.0) -> dict[str, Any]:
        # Default fallback budget if department isn't listed
        dept_key = next(
            (k for k in self.department_budgets if k.lower() == (department or "").lower()),
            None,
        )
        entry = self.department_budgets.get(dept_key, {"cap": 20000, "spent": 10000}) if dept_key else {"cap": 20000, "spent": 10000}
        cap = float(entry["cap"])
        spent = float(entry["spent"])
        projected = spent + float(amount or 0.0)
        utilization = projected / cap if cap > 0 else 0.0
        return {
            "department": dept_key or department or "General",
            "cap": cap,
            "spent": spent,
            "projected": projected,
            "utilization": round(utilization, 4),
            "utilization_pct": round(utilization * 100, 1),
        }

    def is_vendor_approved(self, vendor: str | None) -> bool:
        if not vendor:
            return False
        norm = vendor.strip().lower()
        return any(norm == v.lower() or v.lower() in norm for v in self.approved_vendors)

    def _matches_condition(
        self,
        condition: dict[str, Any],
        ctx: dict[str, Any],
    ) -> tuple[bool, str]:
        field = condition.get("field", "always")
        op = condition.get("op", "always")
        value = condition.get("value")

        raw_amount = float(ctx.get("amount") or 0.0)
        currency = str(ctx.get("currency") or "USD").upper()
        # Normalize INR values proportionally against USD policy tiers (configurable synthetic mapping)
        # Example: ₹50,000 maps to $5,000 policy tier (Manager + IT + Finance, not CFO)
        amount = round(raw_amount / 10.0, 2) if currency == "INR" else raw_amount
        disp_amt = f"₹{raw_amount:,.0f}" if currency == "INR" else f"${raw_amount:,.2f}"
        urgency = str(ctx.get("urgency") or "medium").lower()
        department = str(ctx.get("department") or "")
        vendor = str(ctx.get("vendor") or "")
        workflow_id = str(ctx.get("workflow_id") or "procurement")
        data_access = str(ctx.get("data_access_level") or "internal").lower()
        budget_util = float(ctx.get("budget_utilization") or 0.0)

        if op == "always":
            return True, "Applies globally to all NEXORA AI workflows."
        if op == "eq":
            actual = ctx.get(field)
            matched = str(actual or "").lower() == str(value).lower()
            return matched, f"{field}='{actual}' matches '{value}'."
        if op == "lt":
            matched = amount < float(value)
            return matched, f"Amount {disp_amt} is below configured manager-only threshold."
        if op == "gte":
            matched = amount >= float(value)
            return matched, f"Amount {disp_amt} meets/exceeds policy threshold."
        if op == "between":
            lo, hi = float(value[0]), float(value[1])
            matched = lo <= amount <= hi
            return matched, f"Amount {disp_amt} exceeds manager-only tier and requires higher-level approval."
        if op == "gt":
            if field == "budget_utilization":
                matched = budget_util > float(value)
                return matched, (
                    f"{department} projected quarterly spend is {budget_util * 100:.1f}% of cap "
                    f"(exceeds {float(value) * 100:.0f}% limit)."
                )
            return False, ""
        if op == "lte":
            if field == "budget_utilization":
                matched = budget_util <= float(value)
                return matched, (
                    f"{department} projected quarterly spend is {budget_util * 100:.1f}% of cap "
                    f"(within {float(value) * 100:.0f}% limit)."
                )
            return False, ""
        if op == "in":
            actual = str(ctx.get(field) or data_access).lower() if field == "data_access_level" else urgency
            matched = actual in [str(v).lower() for v in (value or [])]
            return matched, f"{field}='{actual}' is in {value}."
        if op == "in_approved_list":
            approved = self.is_vendor_approved(vendor)
            return approved, f"Vendor '{vendor}' is listed in the Approved Vendor Registry."
        if op == "not_in_approved_list":
            approved = self.is_vendor_approved(vendor)
            return (not approved), f"Vendor '{vendor or 'Unspecified'}' is NOT on the Approved Vendor Registry."
        if op == "urgent_gt":
            matched = urgency in ("high", "critical") and amount > float(value)
            return matched, f"Urgency is '{urgency}' and amount ${amount:,.2f} exceeds ${float(value):,.0f}."
        if op == "amount_gte_or_tech":
            matched = amount >= float(value) or department.lower() in ("engineering", "design")
            return matched, f"Hardware cost ${amount:,.2f} >= ${float(value):,.0f} or department is {department}."
        return False, ""

    def evaluate(
        self,
        workflow_id: str,
        extracted: dict[str, Any],
        raw_text: str = "",
        use_embeddings: bool = True,
    ) -> dict[str, Any]:
        raw_amount = float(extracted.get("amount") or 0.0)
        currency = str(extracted.get("currency") or "USD").upper()
        amount = round(raw_amount / 10.0, 2) if currency == "INR" else raw_amount
        department = str(extracted.get("department") or "Engineering")
        vendor = str(extracted.get("vendor") or "")
        budget = self.get_budget_status(department, amount)
        vendor_approved = self.is_vendor_approved(vendor)

        ctx = {
            **extracted,
            "workflow_id": workflow_id,
            "amount": raw_amount,
            "currency": currency,
            "department": department,
            "vendor": vendor,
            "vendor_approved": vendor_approved,
            "budget_utilization": budget["utilization"],
            "budget_cap": budget["cap"],
            "budget_spent": budget["spent"],
        }

        query = " ".join(
            [
                raw_text,
                workflow_id,
                str(extracted.get("item") or ""),
                vendor,
                department,
                str(extracted.get("urgency") or ""),
                f"${amount:,.0f}" if amount else "",
                str(extracted.get("data_access_level") or ""),
            ]
        )
        retrieved = self.retrieve(query, workflow_id=workflow_id, top_k=16, use_embeddings=use_embeddings)
        score_map = {r["clause_id"]: (r["score"], r["retrieval_method"]) for r in retrieved}

        decisions: list[dict[str, Any]] = []
        effects: dict[str, Any] = {
            "require_steps": [],
            "sla_adjustments": {},
            "expedite_sla_factor": 1.0,
            "notify_vp": False,
            "enforce_hitl": False,
            "vendor_approved": vendor_approved,
            "budget_utilization": budget["utilization"],
            "budget_info": budget,
            "escalations": {},
        }

        for idx, clause in enumerate(self.clauses):
            if clause["workflows"] and workflow_id not in clause["workflows"]:
                continue
            matched, reason = self._matches_condition(clause["condition"], ctx)
            if not matched:
                continue

            c_effects = clause.get("effects", {})
            step_ids = list(c_effects.get("require_steps", []))
            for sid in step_ids:
                if sid not in effects["require_steps"]:
                    effects["require_steps"].append(sid)

            if "sla_adjustment" in c_effects:
                adj = c_effects["sla_adjustment"]
                sid = adj["step_id"]
                effects["sla_adjustments"][sid] = effects["sla_adjustments"].get(sid, 0.0) + float(adj["delta_hours"])
                if sid not in step_ids:
                    step_ids.append(sid)

            if "expedite_sla_factor" in c_effects:
                effects["expedite_sla_factor"] = min(
                    effects["expedite_sla_factor"], float(c_effects["expedite_sla_factor"])
                )
            if c_effects.get("notify_vp"):
                effects["notify_vp"] = True
            if c_effects.get("enforce_hitl"):
                effects["enforce_hitl"] = True
            if "add_escalation" in c_effects and "finance_approval" in step_ids:
                effects["escalations"]["finance_approval"] = c_effects["add_escalation"]

            score, method = score_map.get(clause["clause_id"], (0.45, "keyword_tfidf"))
            # Map global policies nicely to workflow step IDs for UI "Why?" links
            if clause["policy_id"] == "POL-006" and clause["clause_id"] == "POL-006.1":
                step_ids = list(set(step_ids + ["manager_approval", "finance_approval", "it_review", "executive_approval", "security_review", "legal_review", "finance_vendor_setup"]))
            if clause["policy_id"] == "POL-002" and not step_ids:
                step_ids = ["vendor_check"]
            if clause["policy_id"] == "POL-003" and not step_ids:
                step_ids = ["manager_approval", "finance_approval", "notify_completion"]
            if clause["policy_id"] == "POL-004" and not step_ids:
                step_ids = ["intake_validation"]
            if clause["policy_id"] == "POL-008" and not step_ids:
                step_ids = ["finance_approval"]

            decisions.append(
                {
                    "decision_id": f"DEC-{len(decisions) + 1:03d}",
                    "policy_id": clause["policy_id"],
                    "policy_title": clause["policy_title"],
                    "clause_id": clause["clause_id"],
                    "clause_title": clause["title"],
                    "clause_text": clause["text"],
                    "matched_reason": reason,
                    "resulting_action": clause["action"],
                    "severity": clause["severity"],
                    "retrieval_score": max(score, 0.35) if matched else score,
                    "retrieval_method": method,
                    "step_ids": step_ids,
                }
            )

        return {
            "decisions": decisions,
            "retrieved_clauses": retrieved[:6],
            "effects": effects,
            "budget": budget,
            "vendor_approved": vendor_approved,
        }

    def list_policies(self) -> list[dict[str, Any]]:
        clean: list[dict[str, Any]] = []
        for p in self.policies:
            clean.append({k: v for k, v in p.items() if not k.startswith("_")})
        return clean


policy_engine = PolicyEngine()
