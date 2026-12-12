"""Step 8 – Retrieval Grading, Relevance Thresholding, Deduplication, and Safe Query Rewriting."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

from backend.retriever import AdvisoryRetriever, DocumentChunk, RetrievalResult

STOPWORDS: Set[str] = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of", "in", "on", "for",
    "with", "and", "or", "but", "what", "which", "who", "how", "when", "where", "why", "can",
    "could", "would", "should", "do", "does", "did", "i", "my", "me", "you", "your", "it", "this",
    "that", "tell", "explain", "about", "please", "give", "show",
}

QUERY_SYNONYM_MAP: Dict[str, str] = {
    "py": "Python",
    "pythn": "Python",
    "viz": "Data Visualisation",
    "visualization": "Data Visualisation",
    "data visualization": "Data Visualisation",
    "stats": "Statistics",
    "stat": "Statistics",
    "req": "Requirements Gathering",
    "requirements": "Requirements Gathering",
    "comm": "Communication",
    "ba": "Business Analyst",
    "da": "Data Analyst",
    "ds": "Data Steward",
    "cert": "certificate assessment guarantee",
    "certificate": "certificate assessment R9 R10",
    "certified": "certificate assessment R9 R10",
    "budget": "annual budget cap R1 R7",
    "budjet": "annual budget cap R1 R7",
    "hours": "weekly study limit R2 R3",
    "prereq": "prerequisite order R5 R6",
    "prerequiste": "prerequisite order R5 R6",
    "governance": "Data Governance",
    "ml": "Machine Learning",
    "dl": "Deep Learning",
    "genai": "Generative AI",
    "k8s": "Kubernetes",
    "js": "JavaScript",
}


def _meaningful_tokens(text: str) -> Set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 1 and t not in STOPWORDS}


class RetrievalGrader:
    """Evaluates retrieved chunks for relevance/completeness and performs safe synonym rewriting."""

    def __init__(self, retriever: Optional[AdvisoryRetriever] = None, max_retries: int = 2) -> None:
        self.retriever = retriever or AdvisoryRetriever()
        self.max_retries = max_retries

    def rewrite_query(self, query: str, attempt: int) -> Optional[str]:
        """Rewrite ONLY when domain abbreviations/synonyms expand the query; never inject generic policy noise."""
        q = (query or "").strip()
        tokens = q.lower().split()
        expanded_parts: List[str] = []
        replaced = False
        for tok in tokens:
            clean = tok.strip("?,!.:;")
            if clean in QUERY_SYNONYM_MAP:
                expanded_parts.append(QUERY_SYNONYM_MAP[clean])
                replaced = True
            else:
                expanded_parts.append(tok)

        if replaced:
            rewritten = " ".join(expanded_parts)
            if rewritten.lower() != q.lower():
                return rewritten
        if attempt == 1:
            # Check multi-word phrase synonyms
            q_low = q.lower()
            for phrase, target in QUERY_SYNONYM_MAP.items():
                if " " in phrase and phrase in q_low:
                    return q_low.replace(phrase, target)
        return None

    def _deduplicate_result(self, result: RetrievalResult) -> RetrievalResult:
        seen_ids: Set[str] = set()
        seen_texts: Set[str] = set()
        dedup_chunks: List[DocumentChunk] = []
        dedup_scores: List[float] = []
        for chunk, score in zip(result.chunks, result.scores):
            norm_text = " ".join(chunk.text.lower().split())[:180]
            if chunk.chunk_id in seen_ids or norm_text in seen_texts:
                continue
            seen_ids.add(chunk.chunk_id)
            seen_texts.add(norm_text)
            dedup_chunks.append(chunk)
            dedup_scores.append(score)
        return RetrievalResult(
            query=result.query,
            chunks=dedup_chunks,
            scores=dedup_scores,
            found=len(dedup_chunks) > 0,
            error=result.error,
        )

    def grade_result(
        self,
        original_query: str,
        evaluated_query: str,
        result: RetrievalResult,
        expected_entity: Optional[str] = None,
        min_score: float = 1.2,
    ) -> Dict[str, Any]:
        """Grade whether retrieved results truly match the user's query with sufficient relevance."""
        if not result.found or not result.chunks:
            return {
                "passed": False,
                "grade": "insufficient",
                "reason": result.error or "No relevant chunks retrieved.",
                "top_score": 0.0,
            }

        top_score = max(result.scores) if result.scores else 0.0
        if top_score < min_score:
            return {
                "passed": False,
                "grade": "low_relevance",
                "reason": f"Top retrieval score ({top_score:.2f}) is below threshold ({min_score:.2f}).",
                "top_score": top_score,
            }

        # Verify actual token overlap with original query (or its synonym-expanded tokens)
        expected_tokens = _meaningful_tokens(evaluated_query) or _meaningful_tokens(original_query)
        if not expected_tokens:
            return {
                "passed": False,
                "grade": "non_substantive_query",
                "reason": "Query has no domain-searchable terms.",
                "top_score": top_score,
            }

        relevant_chunks: List[DocumentChunk] = []
        relevant_scores: List[float] = []
        for chunk, score in zip(result.chunks, result.scores):
            chunk_tokens = _meaningful_tokens(f"{chunk.section} {chunk.text}")
            if expected_tokens & chunk_tokens and score >= min_score:
                relevant_chunks.append(chunk)
                relevant_scores.append(score)

        if not relevant_chunks:
            return {
                "passed": False,
                "grade": "irrelevant_match",
                "reason": "Retrieved chunks lacked meaningful overlap with the query.",
                "top_score": top_score,
            }

        if expected_entity:
            entity_matches = [c for c in relevant_chunks if c.metadata.get("entity") == expected_entity]
            if not entity_matches:
                return {
                    "passed": False,
                    "grade": "entity_mismatch",
                    "reason": f"Retrieved chunks do not match expected entity '{expected_entity}'.",
                    "top_score": top_score,
                }

        if expected_entity == "course":
            for c in relevant_chunks:
                if "prerequisite_id" not in c.metadata:
                    return {
                        "passed": False,
                        "grade": "incomplete_metadata",
                        "reason": f"Course chunk '{c.chunk_id}' is missing prerequisite metadata.",
                        "top_score": top_score,
                    }

        result.chunks = relevant_chunks
        result.scores = relevant_scores
        return {
            "passed": True,
            "grade": "relevant",
            "reason": "Retrieved evidence passed relevance, token overlap, and completeness checks.",
            "top_score": max(relevant_scores),
        }

    def retrieve_with_grading(
        self,
        query: str,
        source_filter: Optional[str] = None,
        entity_filter: Optional[str] = None,
        top_k: int = 5,
        min_score: float = 1.2,
    ) -> Dict[str, Any]:
        """Run retrieval, deduplicate, grade relevance, and perform safe bounded synonym rewrites."""
        attempts_log: List[Dict[str, Any]] = []
        current_query = (query or "").strip()

        for attempt in range(self.max_retries + 1):
            raw_res = self.retriever.retrieve(
                query=current_query,
                source_filter=source_filter,
                entity_filter=entity_filter,
                top_k=top_k,
            )
            res = self._deduplicate_result(raw_res)
            grade = self.grade_result(
                original_query=query,
                evaluated_query=current_query,
                result=res,
                expected_entity=entity_filter,
                min_score=min_score,
            )
            attempts_log.append(
                {
                    "attempt": attempt + 1,
                    "query": current_query,
                    "passed": grade["passed"],
                    "grade": grade["grade"],
                    "reason": grade["reason"],
                    "result_count": len(res.chunks) if grade["passed"] else 0,
                }
            )
            if grade["passed"]:
                return {
                    "success": True,
                    "final_query": current_query,
                    "rewritten": attempt > 0,
                    "result": res,
                    "grade": grade,
                    "attempts": attempts_log,
                }
            if attempt < self.max_retries:
                rewritten = self.rewrite_query(query, attempt + 1)
                if not rewritten:
                    break
                current_query = rewritten

        return {
            "success": False,
            "final_query": current_query,
            "rewritten": len(attempts_log) > 1,
            "result": RetrievalResult(
                query=query,
                found=False,
                error=f"Insufficient reliable evidence found for '{query}'.",
            ),
            "grade": attempts_log[-1],
            "attempts": attempts_log,
        }

    def grade_advisory_context(
        self,
        employee_id: str,
        target_role: str,
        skill_gaps: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Step 8 check inside the advisory workflow: verify employee, role, skill courses, and policy."""
        emp_res = self.retriever.retrieve_employee(employee_id)
        role_res = self.retriever.retrieve_competencies(target_role)
        policy_res = self.retriever.retrieve_policy("budget weekly study prerequisite certification")

        skill_checks: List[Dict[str, Any]] = []
        for gap in skill_gaps:
            sk = gap["skill"]
            c_res = self.retriever.retrieve_courses_for_skill(sk, max_level=gap["required_proficiency"])
            if not c_res.found:
                rewritten = self.rewrite_query(sk, 1)
                if rewritten:
                    c_res = self.retriever.retrieve_courses_for_skill(rewritten)
            skill_checks.append(
                {
                    "skill": sk,
                    "courses_found": c_res.found,
                    "course_count": len(c_res.chunks),
                    "note": "Catalogue courses matched." if c_res.found else f"No course available for {sk}.",
                }
            )

        all_ok = emp_res.found and role_res.found and policy_res.found
        return {
            "passed": all_ok,
            "employee_retrieved": emp_res.found,
            "role_retrieved": role_res.found,
            "policy_retrieved": policy_res.found,
            "skill_checks": skill_checks,
        }
