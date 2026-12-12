"""Step 1 – Retriever: Multi-source indexing and metadata-aware retrieval across CSV, XLSX, and PDF."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from backend.data_loader import DataStore, get_data_store


@dataclass
class DocumentChunk:
    chunk_id: str
    source_file: str
    source_type: str  # csv | xlsx | pdf
    section: str
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RetrievalResult:
    query: str
    chunks: List[DocumentChunk] = field(default_factory=list)
    scores: List[float] = field(default_factory=list)
    found: bool = False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "found": self.found,
            "error": self.error,
            "results": [
                {
                    "chunk_id": c.chunk_id,
                    "source_file": c.source_file,
                    "source_type": c.source_type,
                    "section": c.section,
                    "score": round(s, 4),
                    "metadata": c.metadata,
                    "text": c.text,
                }
                for c, s in zip(self.chunks, self.scores)
            ],
        }


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class AdvisoryRetriever:
    """Indexes employee skills, courses, competency matrix, learning policy, and role descriptions."""

    def __init__(self, store: Optional[DataStore] = None) -> None:
        self.store = store or get_data_store()
        self.chunks: List[DocumentChunk] = []
        self._doc_freq: Counter[str] = Counter()
        self._chunk_tokens: List[Counter[str]] = []
        self.build_index()

    def build_index(self) -> None:
        self.chunks = []
        # 1. Employee skills + completed courses (CSV)
        for emp_id in self.store.list_employees():
            skills = self.store.get_employee_skills(emp_id)
            completed = self.store.get_completed_courses(emp_id)
            skills_str = ", ".join(f"{k} (Level {v})" for k, v in skills.items()) or "None recorded"
            comp_str = ", ".join(completed) or "None"
            self.chunks.append(
                DocumentChunk(
                    chunk_id=f"emp_{emp_id}",
                    source_file="employee_skills.csv",
                    source_type="csv",
                    section=f"Employee {emp_id}",
                    text=f"Employee {emp_id} current skills: {skills_str}. Completed courses: {comp_str}.",
                    metadata={
                        "entity": "employee",
                        "employee_id": emp_id,
                        "skills": skills,
                        "completed_courses": completed,
                    },
                )
            )

        # 2. Courses catalogue (CSV)
        if not self.store.courses_df.empty:
            for _, row in self.store.courses_df.iterrows():
                raw_p = row["prerequisite_id"]
                prereq_clean = None if raw_p is None or str(raw_p).strip().lower() in {"", "none", "nan", "<na>", "-"} else str(raw_p).strip().upper()
                prereq = prereq_clean or "None"
                self.chunks.append(
                    DocumentChunk(
                        chunk_id=f"course_{row['course_id']}",
                        source_file="courses.csv",
                        source_type="csv",
                        section=f"{row['course_id']} - {row['title']}",
                        text=(
                            f"Course {row['course_id']}: {row['title']}. Skill: {row['skill']}. "
                            f"Level: {row['level']}. Duration: {row['hours']} hours. "
                            f"Cost: {row['cost']} CU. Prerequisite: {prereq}."
                        ),
                        metadata={
                            "entity": "course",
                            "course_id": row["course_id"],
                            "title": row["title"],
                            "skill": row["skill"],
                            "level": int(row["level"]),
                            "hours": float(row["hours"]),
                            "cost": float(row["cost"]),
                            "prerequisite_id": prereq_clean,
                        },
                    )
                )

        # 3. Competency matrix (XLSX)
        if not self.store.competency_df.empty:
            for role, group in self.store.competency_df.groupby("role", sort=False):
                reqs = ", ".join(
                    f"{r['skill']} (Required Level {int(r['required_proficiency'])})"
                    for _, r in group.iterrows()
                )
                role_desc = self.store.role_descriptions.get(role, {}).get("description", "")
                self.chunks.append(
                    DocumentChunk(
                        chunk_id=f"role_{role.lower().replace(' ', '_')}",
                        source_file="competency_matrix.xlsx",
                        source_type="xlsx",
                        section=f"Role: {role}",
                        text=f"Target role {role}. {role_desc} Required competencies: {reqs}.",
                        metadata={
                            "entity": "competency",
                            "role": role,
                            "requirements": [
                                {"skill": r["skill"], "required_proficiency": int(r["required_proficiency"])}
                                for _, r in group.iterrows()
                            ],
                        },
                    )
                )

        # 4. Learning policy (PDF)
        for sec in self.store.policy.sections:
            self.chunks.append(
                DocumentChunk(
                    chunk_id=sec["section_id"],
                    source_file="learning_policy.pdf",
                    source_type="pdf",
                    section=sec["title"],
                    text=sec["content"],
                    metadata={"entity": "policy", "document_id": self.store.policy.document_id},
                )
            )

        # 5. Role descriptions (PDF)
        for role, info in self.store.role_descriptions.items():
            self.chunks.append(
                DocumentChunk(
                    chunk_id=f"roledesc_{role.lower().replace(' ', '_')}",
                    source_file="role_descriptions.pdf",
                    source_type="pdf",
                    section=f"Role Description: {role}",
                    text=f"{role}: {info.get('description', '')}",
                    metadata={"entity": "role_description", "role": role},
                )
            )

        # 6. Curated supplemental courses (CSV)
        if not self.store.curated_courses_df.empty:
            for _, row in self.store.curated_courses_df.iterrows():
                raw_p = row["prerequisite_id"]
                prereq_clean = (
                    None
                    if raw_p is None or str(raw_p).strip().lower() in {"", "none", "nan", "<na>", "-"}
                    else str(raw_p).strip().upper()
                )
                self.chunks.append(
                    DocumentChunk(
                        chunk_id=f"curated_{row['course_id']}",
                        source_file="curated_courses_catalog.csv",
                        source_type="csv",
                        section=f"{row['course_id']} - {row['title']} ({row['category']})",
                        text=(
                            f"Curated Sample Course {row['course_id']}: {row['title']}. Category: {row['category']}. "
                            f"Skills: {row['skills_covered']}. Level: {row['level']}. Duration: {row['hours']} hours. "
                            f"Cost: {row['cost']} CU. Prerequisite: {prereq_clean or 'None'}. {row['description']}"
                        ),
                        metadata={
                            "entity": "curated_course",
                            "course_id": row["course_id"],
                            "title": row["title"],
                            "category": row["category"],
                            "skill": row["skill"],
                            "level": int(row["level"]),
                            "hours": float(row["hours"]),
                            "cost": float(row["cost"]),
                            "prerequisite_id": prereq_clean,
                            "source_status": "Curated Sample Course",
                        },
                    )
                )

        # Precompute TF-IDF document frequencies
        self._chunk_tokens = [Counter(_tokenize(f"{c.section} {c.text}")) for c in self.chunks]
        self._doc_freq = Counter()
        for tok_counts in self._chunk_tokens:
            for tok in tok_counts.keys():
                self._doc_freq[tok] += 1

    def retrieve(
        self,
        query: str,
        source_filter: Optional[str] = None,
        entity_filter: Optional[str] = None,
        top_k: int = 5,
    ) -> RetrievalResult:
        q = (query or "").strip()
        if not q:
            return RetrievalResult(query=q, found=False, error="Empty retrieval query.")

        q_tokens = _tokenize(q)
        if not q_tokens:
            return RetrievalResult(query=q, found=False, error="Query contains no searchable tokens.")

        n_docs = max(len(self.chunks), 1)
        scored: List[tuple[DocumentChunk, float]] = []
        q_counter = Counter(q_tokens)

        for chunk, doc_counts in zip(self.chunks, self._chunk_tokens):
            if source_filter and chunk.source_file != source_filter:
                continue
            if entity_filter and chunk.metadata.get("entity") != entity_filter:
                continue

            score = 0.0
            for tok, q_tf in q_counter.items():
                if tok in doc_counts:
                    idf = math.log(1 + (n_docs / (1 + self._doc_freq[tok])))
                    tf = 1 + math.log(doc_counts[tok])
                    score += tf * idf * q_tf

            # Exact phrase / identifier boost
            q_lower = q.lower()
            if q_lower in chunk.section.lower():
                score += 4.0
            if q_lower in chunk.text.lower():
                score += 2.0

            if score > 0:
                scored.append((chunk, score))

        scored.sort(key=lambda item: item[1], reverse=True)
        top = scored[:top_k]
        if not top:
            return RetrievalResult(
                query=q,
                found=False,
                error=f"No matching records found for query '{q}'.",
            )
        return RetrievalResult(
            query=q,
            chunks=[c for c, _ in top],
            scores=[s for _, s in top],
            found=True,
        )

    def retrieve_employee(self, employee_id: str) -> RetrievalResult:
        eid = (employee_id or "").strip().upper()
        matches = [
            c
            for c in self.chunks
            if c.metadata.get("entity") == "employee" and c.metadata.get("employee_id") == eid
        ]
        if not matches:
            return RetrievalResult(query=eid, found=False, error=f"Employee ID '{eid}' not found.")
        return RetrievalResult(query=eid, chunks=matches, scores=[10.0], found=True)

    def retrieve_competencies(self, role: str) -> RetrievalResult:
        r_clean = (role or "").strip().lower()
        matches = [
            c
            for c in self.chunks
            if c.metadata.get("entity") == "competency" and c.metadata.get("role", "").lower() == r_clean
        ]
        if not matches:
            return RetrievalResult(query=role, found=False, error=f"Target role '{role}' not found in competency matrix.")
        return RetrievalResult(query=role, chunks=matches, scores=[10.0], found=True)

    def retrieve_courses_for_skill(self, skill: str, max_level: Optional[int] = None) -> RetrievalResult:
        s_clean = (skill or "").strip().lower()
        matches = [
            c
            for c in self.chunks
            if c.metadata.get("entity") == "course"
            and c.metadata.get("skill", "").lower() == s_clean
            and (max_level is None or int(c.metadata.get("level", 0)) <= max_level)
        ]
        matches.sort(key=lambda c: int(c.metadata.get("level", 0)))
        if not matches:
            return RetrievalResult(query=skill, found=False, error=f"No course available for skill '{skill}'.")
        return RetrievalResult(query=skill, chunks=matches, scores=[10.0] * len(matches), found=True)

    def retrieve_prerequisites(self, course_id: str) -> RetrievalResult:
        cid = (course_id or "").strip().upper()
        course_map = {
            c.metadata.get("course_id"): c
            for c in self.chunks
            if c.metadata.get("entity") == "course"
        }
        if cid not in course_map:
            return RetrievalResult(query=cid, found=False, error=f"Course '{cid}' not found.")
        chain: List[DocumentChunk] = []
        visited = set()
        curr = course_map[cid].metadata.get("prerequisite_id")
        while curr and curr not in visited:
            visited.add(curr)
            if curr in course_map:
                chain.append(course_map[curr])
                curr = course_map[curr].metadata.get("prerequisite_id")
            else:
                return RetrievalResult(
                    query=cid,
                    chunks=chain,
                    scores=[5.0] * len(chain),
                    found=False,
                    error=f"Prerequisite '{curr}' for course '{cid}' is missing from catalogue.",
                )
        chain.reverse()
        return RetrievalResult(
            query=cid,
            chunks=chain,
            scores=[10.0] * len(chain),
            found=True,
        )

    def retrieve_policy(self, query: str, top_k: int = 4) -> RetrievalResult:
        return self.retrieve(query=query, source_filter="learning_policy.pdf", top_k=top_k)
