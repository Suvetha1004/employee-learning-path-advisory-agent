"""Dataset loading, normalization, PDF extraction, and integrity validation."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import pandas as pd
from pypdf import PdfReader

from backend.config import settings


class DatasetLoadError(Exception):
    """Raised when a required dataset file is missing or unreadable."""


@dataclass
class PolicyConfig:
    document_id: str = "BL-DEMO-LD-01"
    currency_unit: str = "CU"
    annual_budget_cap: float = 600.0
    min_weekly_hours: float = 2.0
    max_weekly_hours: float = 8.0
    max_duration_weeks: int = 26
    certification_requires_assessment: bool = True
    no_guarantee_statement: str = "I cannot guarantee certification or promotion."
    raw_text: str = ""
    sections: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class DataValidationReport:
    valid: bool
    files_status: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def _read_csv_skipping_banner(path: Path, expected_cols: set[str]) -> pd.DataFrame:
    """Read a CSV file, skipping comment lines (#) and optional synthetic-data banners."""
    if not path.exists():
        raise DatasetLoadError(f"Required dataset file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        non_empty = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]

    if not non_empty:
        raise DatasetLoadError(f"Dataset file is empty: {path}")

    first_row = next(csv.reader([non_empty[0]]))
    first_joined = ",".join(first_row).strip().lower()
    normalized_first = {c.strip().lower() for c in first_row if c.strip()}
    skip_banner = False
    if not (normalized_first & expected_cols) and (
        "not real" in first_joined or "synthetic" in first_joined or len(first_row) == 1
    ):
        skip_banner = True

    data_lines = non_empty[1:] if skip_banner else non_empty
    if not data_lines:
        raise DatasetLoadError(f"Dataset file has no header row: {path}")

    import io
    df = pd.read_csv(io.StringIO("".join(data_lines)), dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _read_excel_skipping_banner(path: Path, expected_cols: set[str]) -> pd.DataFrame:
    """Read an XLSX sheet, skipping an optional banner row on row 1."""
    if not path.exists():
        raise DatasetLoadError(f"Required dataset file not found: {path}")

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise DatasetLoadError(f"Excel dataset is empty: {path}")

    header_idx = 0
    first_cells = {str(c).strip().lower() for c in rows[0] if c is not None}
    if not (first_cells & expected_cols) and len(rows) > 1:
        second_cells = {str(c).strip().lower() for c in rows[1] if c is not None}
        if second_cells & expected_cols:
            header_idx = 1

    headers = [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(rows[header_idx])]
    data_rows = rows[header_idx + 1 :]
    df = pd.DataFrame(data_rows, columns=headers)
    df = df.dropna(how="all")
    return df


def _extract_pdf_pages(path: Path) -> List[Tuple[int, str]]:
    """Extract text per page from a PDF file."""
    if not path.exists():
        raise DatasetLoadError(f"Required PDF document not found: {path}")
    reader = PdfReader(str(path))
    pages: List[Tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        pages.append((idx, text))
    return pages


def _parse_learning_policy(pages: List[Tuple[int, str]]) -> PolicyConfig:
    """Parse structured rules and numeric limits from learning_policy.pdf."""
    full_text = "\n\n".join(text for _, text in pages if text)
    cfg = PolicyConfig(raw_text=full_text)

    if m := re.search(r"Document ID\s+([A-Z0-9\-]+)", full_text):
        cfg.document_id = m.group(1).strip()
    if m := re.search(r"(\d+(?:\.\d+)?)\s*CU\s*or\s*less", full_text, re.IGNORECASE):
        cfg.annual_budget_cap = float(m.group(1))
    if m := re.search(r"Weekly study hours are from\s*(\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)", full_text, re.IGNORECASE):
        cfg.min_weekly_hours = float(m.group(1))
        cfg.max_weekly_hours = float(m.group(2))
    if m := re.search(r"is\s*(\d+)\s*weeks\s*or\s*less", full_text, re.IGNORECASE):
        cfg.max_duration_weeks = int(m.group(1))

    # Split into logical rule and policy sections for RAG chunking
    section_pattern = re.compile(
        r"(?=(?:^|\n)(?:\d+\.\s+[A-Z][^\n]+|R\d+:\s+[^\n]+|Certification Rules))",
        re.MULTILINE,
    )
    raw_sections = [s.strip() for s in section_pattern.split(full_text) if s and s.strip()]
    sections: List[Dict[str, str]] = []
    for i, sec in enumerate(raw_sections):
        first_line = sec.splitlines()[0].strip()
        sections.append(
            {
                "section_id": f"policy_sec_{i+1}",
                "title": first_line[:120],
                "content": sec,
            }
        )
    if not sections and full_text:
        sections.append({"section_id": "policy_sec_1", "title": "Learning Policy", "content": full_text})
    cfg.sections = sections
    return cfg


def _parse_role_descriptions(pages: List[Tuple[int, str]]) -> Dict[str, Dict[str, Any]]:
    """Parse role overview descriptions from role_descriptions.pdf."""
    full_text = "\n".join(text for _, text in pages if text)
    roles: Dict[str, Dict[str, Any]] = {}
    known_roles = ["Data Analyst", "Business Analyst", "Data Steward"]
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]

    for idx, line in enumerate(lines):
        if line in known_roles:
            desc_parts: List[str] = []
            for next_ln in lines[idx + 1 :]:
                if next_ln in known_roles or next_ln.startswith("Required skill"):
                    break
                desc_parts.append(next_ln)
            roles[line] = {
                "role": line,
                "description": " ".join(desc_parts).strip(),
            }
    return roles


class DataStore:
    """In-memory validated store over CSV, XLSX, and PDF data sources."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir or settings.data_dir).resolve()
        self.employee_skills_df: pd.DataFrame = pd.DataFrame()
        self.completed_courses_df: pd.DataFrame = pd.DataFrame()
        self.courses_df: pd.DataFrame = pd.DataFrame()
        self.curated_courses_df: pd.DataFrame = pd.DataFrame()
        self.competency_df: pd.DataFrame = pd.DataFrame()
        self.test_scenarios_df: pd.DataFrame = pd.DataFrame()
        self.policy: PolicyConfig = PolicyConfig()
        self.role_descriptions: Dict[str, Dict[str, Any]] = {}
        self.validation_report: DataValidationReport = DataValidationReport(valid=False)
        self.load_all()

    def load_all(self) -> DataValidationReport:
        warnings: List[str] = []
        errors: List[str] = []
        files_status: Dict[str, Dict[str, Any]] = {}

        # 1. employee_skills.csv
        emp_path = self.data_dir / "employee_skills.csv"
        try:
            df_emp = _read_csv_skipping_banner(emp_path, {"employee_id", "skill", "proficiency"})
            df_emp = df_emp.rename(columns={c: c.lower() for c in df_emp.columns})
            required = {"employee_id", "skill", "proficiency"}
            if not required.issubset(df_emp.columns):
                raise DatasetLoadError(f"employee_skills.csv missing columns: {required - set(df_emp.columns)}")
            df_emp = df_emp.dropna(subset=["employee_id", "skill"])
            df_emp["employee_id"] = df_emp["employee_id"].astype(str).str.strip().str.upper()
            df_emp["skill"] = df_emp["skill"].astype(str).str.strip()
            df_emp = df_emp[(df_emp["employee_id"] != "") & (df_emp["skill"] != "")]
            df_emp["proficiency"] = pd.to_numeric(df_emp["proficiency"], errors="coerce")
            invalid_prof = df_emp["proficiency"].isna() | (df_emp["proficiency"] < 0) | (df_emp["proficiency"] > 3)
            if invalid_prof.any():
                warnings.append(f"Dropped {int(invalid_prof.sum())} invalid proficiency rows in employee_skills.csv")
                df_emp = df_emp[~invalid_prof]
            df_emp["proficiency"] = df_emp["proficiency"].astype(int)
            dups = df_emp.duplicated(subset=["employee_id", "skill"], keep="last")
            if dups.any():
                warnings.append(f"Deduplicated {int(dups.sum())} duplicate (employee_id, skill) records")
                df_emp = df_emp[~dups]
            self.employee_skills_df = df_emp.reset_index(drop=True)
            files_status["employee_skills.csv"] = {
                "loaded": True,
                "rows": len(self.employee_skills_df),
                "unique_employees": int(self.employee_skills_df["employee_id"].nunique()),
                "path": str(emp_path),
            }
        except Exception as exc:
            errors.append(str(exc))
            files_status["employee_skills.csv"] = {"loaded": False, "error": str(exc), "path": str(emp_path)}

        # 2. completed_courses.csv (supports both long `employee_id,course_id` and wide `employee_id,completed_courses`)
        comp_courses_path = self.data_dir / "completed_courses.csv"
        if comp_courses_path.exists():
            try:
                df_cc = _read_csv_skipping_banner(
                    comp_courses_path,
                    {"employee_id", "course_id", "completed_courses", "completed course ids"},
                )
                df_cc = df_cc.rename(columns={c: c.lower().strip() for c in df_cc.columns})
                if "employee_id" not in df_cc.columns:
                    raise DatasetLoadError("completed_courses.csv missing 'employee_id' column")

                df_cc = df_cc.dropna(subset=["employee_id"])
                df_cc["employee_id"] = df_cc["employee_id"].astype(str).str.strip().str.upper()

                if "course_id" in df_cc.columns:
                    df_cc["course_id"] = df_cc["course_id"].fillna("").astype(str).str.strip().str.upper()
                    df_cc = df_cc[df_cc["course_id"] != ""]
                    grouped = (
                        df_cc.groupby("employee_id", sort=False)["course_id"]
                        .apply(lambda s: ", ".join(dict.fromkeys(s.tolist())))
                        .reset_index()
                        .rename(columns={"course_id": "completed_courses"})
                    )
                    self.completed_courses_df = grouped
                else:
                    comp_col = next((c for c in df_cc.columns if "completed" in c or "course" in c), None)
                    if not comp_col:
                        raise DatasetLoadError("completed_courses.csv missing 'course_id' or 'completed_courses' column")
                    df_cc = df_cc.rename(columns={comp_col: "completed_courses"})
                    df_cc["completed_courses"] = df_cc["completed_courses"].fillna("").astype(str)
                    self.completed_courses_df = df_cc.drop_duplicates(subset=["employee_id"], keep="last").reset_index(drop=True)

                files_status["completed_courses.csv"] = {
                    "loaded": True,
                    "rows": len(self.completed_courses_df),
                    "path": str(comp_courses_path),
                }
            except Exception as exc:
                warnings.append(f"completed_courses.csv warning: {exc}")
                files_status["completed_courses.csv"] = {"loaded": False, "error": str(exc), "path": str(comp_courses_path)}
        else:
            self.completed_courses_df = pd.DataFrame(columns=["employee_id", "completed_courses"])
            files_status["completed_courses.csv"] = {"loaded": False, "optional": True, "path": str(comp_courses_path)}

        # 3. courses.csv
        courses_path = self.data_dir / "courses.csv"
        try:
            df_c = _read_csv_skipping_banner(
                courses_path, {"course_id", "id", "title", "skill", "level", "hours", "cost"}
            )
            alias = {
                "id": "course_id",
                "title": "title",
                "skill": "skill",
                "level": "level",
                "hours": "hours",
                "cost": "cost",
                "needs": "prerequisite_id",
                "prerequisite_id": "prerequisite_id",
            }
            df_c = df_c.rename(columns={c: alias.get(c.lower(), c.lower()) for c in df_c.columns})
            required_c = {"course_id", "title", "skill", "level", "hours", "cost", "prerequisite_id"}
            if not required_c.issubset(df_c.columns):
                raise DatasetLoadError(f"courses.csv missing columns: {required_c - set(df_c.columns)}")
            df_c["course_id"] = df_c["course_id"].astype(str).str.strip().str.upper()
            df_c["title"] = df_c["title"].astype(str).str.strip()
            df_c["skill"] = df_c["skill"].astype(str).str.strip()
            df_c["level"] = pd.to_numeric(df_c["level"], errors="coerce")
            df_c["hours"] = pd.to_numeric(df_c["hours"], errors="coerce")
            df_c["cost"] = pd.to_numeric(df_c["cost"], errors="coerce")

            invalid_c = (
                df_c["level"].isna()
                | df_c["hours"].isna()
                | df_c["cost"].isna()
                | (df_c["hours"] <= 0)
                | (df_c["cost"] < 0)
            )
            if invalid_c.any():
                warnings.append(f"Dropped {int(invalid_c.sum())} invalid course rows in courses.csv")
                df_c = df_c[~invalid_c]
            df_c["level"] = df_c["level"].astype(int)
            df_c["hours"] = df_c["hours"].astype(float)
            df_c["cost"] = df_c["cost"].astype(float)

            def _clean_prereq(val: Any) -> Optional[str]:
                if val is None or pd.isna(val):
                    return None
                s = str(val).strip().upper()
                if s in {"", "-", "NONE", "NULL", "NAN", "N/A", "<NA>"}:
                    return None
                return s

            cleaned_prereqs = [_clean_prereq(v) for v in df_c["prerequisite_id"].tolist()]
            df_c["prerequisite_id"] = pd.Series(cleaned_prereqs, index=df_c.index, dtype=object)
            dup_c = df_c.duplicated(subset=["course_id"], keep="first")
            if dup_c.any():
                warnings.append(f"Removed {int(dup_c.sum())} duplicate courses by course_id")
                df_c = df_c[~dup_c]
            self.courses_df = df_c.reset_index(drop=True)
            files_status["courses.csv"] = {
                "loaded": True,
                "rows": len(self.courses_df),
                "path": str(courses_path),
            }
        except Exception as exc:
            errors.append(str(exc))
            files_status["courses.csv"] = {"loaded": False, "error": str(exc), "path": str(courses_path)}

        # 4. competency_matrix.xlsx
        matrix_path = self.data_dir / "competency_matrix.xlsx"
        try:
            df_m = _read_excel_skipping_banner(matrix_path, {"role", "skill", "required_proficiency"})
            df_m = df_m.rename(columns={c: c.lower().strip() for c in df_m.columns})
            required_m = {"role", "skill", "required_proficiency"}
            if not required_m.issubset(df_m.columns):
                raise DatasetLoadError(f"competency_matrix.xlsx missing columns: {required_m - set(df_m.columns)}")
            df_m["role"] = df_m["role"].astype(str).str.strip()
            df_m["skill"] = df_m["skill"].astype(str).str.strip()
            df_m["required_proficiency"] = pd.to_numeric(df_m["required_proficiency"], errors="coerce")
            invalid_m = df_m["required_proficiency"].isna() | (df_m["required_proficiency"] < 1)
            if invalid_m.any():
                warnings.append(f"Dropped {int(invalid_m.sum())} invalid rows in competency_matrix.xlsx")
                df_m = df_m[~invalid_m]
            df_m["required_proficiency"] = df_m["required_proficiency"].astype(int)
            dup_m = df_m.duplicated(subset=["role", "skill"], keep="first")
            if dup_m.any():
                warnings.append(f"Deduplicated {int(dup_m.sum())} rows in competency_matrix.xlsx")
                df_m = df_m[~dup_m]
            self.competency_df = df_m.reset_index(drop=True)
            files_status["competency_matrix.xlsx"] = {
                "loaded": True,
                "rows": len(self.competency_df),
                "roles": self.competency_df["role"].unique().tolist(),
                "path": str(matrix_path),
            }
        except Exception as exc:
            errors.append(str(exc))
            files_status["competency_matrix.xlsx"] = {"loaded": False, "error": str(exc), "path": str(matrix_path)}

        # 5. learning_policy.pdf
        policy_path = self.data_dir / "learning_policy.pdf"
        try:
            pages = _extract_pdf_pages(policy_path)
            self.policy = _parse_learning_policy(pages)
            files_status["learning_policy.pdf"] = {
                "loaded": True,
                "pages": len(pages),
                "sections": len(self.policy.sections),
                "document_id": self.policy.document_id,
                "path": str(policy_path),
            }
        except Exception as exc:
            errors.append(str(exc))
            files_status["learning_policy.pdf"] = {"loaded": False, "error": str(exc), "path": str(policy_path)}

        # 6. role_descriptions.pdf (optional enrichment)
        roles_pdf_path = self.data_dir / "role_descriptions.pdf"
        if roles_pdf_path.exists():
            try:
                role_pages = _extract_pdf_pages(roles_pdf_path)
                self.role_descriptions = _parse_role_descriptions(role_pages)
                files_status["role_descriptions.pdf"] = {
                    "loaded": True,
                    "pages": len(role_pages),
                    "roles": list(self.role_descriptions.keys()),
                    "path": str(roles_pdf_path),
                }
            except Exception as exc:
                warnings.append(f"role_descriptions.pdf warning: {exc}")
                files_status["role_descriptions.pdf"] = {"loaded": False, "error": str(exc), "path": str(roles_pdf_path)}
        else:
            files_status["role_descriptions.pdf"] = {"loaded": False, "optional": True, "path": str(roles_pdf_path)}

        # 7. test_scenarios.csv (optional reference)
        scenarios_path = self.data_dir / "test_scenarios.csv"
        if scenarios_path.exists():
            try:
                self.test_scenarios_df = _read_csv_skipping_banner(scenarios_path, {"test_id", "scenario_id", "employee_id"})
                files_status["test_scenarios.csv"] = {
                    "loaded": True,
                    "rows": len(self.test_scenarios_df),
                    "path": str(scenarios_path),
                }
            except Exception as exc:
                warnings.append(f"test_scenarios.csv warning: {exc}")

        # 8. curated_courses_catalog.csv (supplemental curated catalog — does NOT modify courses.csv)
        curated_path = self.data_dir / "curated_courses_catalog.csv"
        if curated_path.exists():
            try:
                df_cur = _read_csv_skipping_banner(
                    curated_path, {"course_id", "title", "category", "skill", "level", "hours", "cost"}
                )
                df_cur = df_cur.rename(columns={c: c.lower().strip() for c in df_cur.columns})
                df_cur["course_id"] = df_cur["course_id"].astype(str).str.strip().str.upper()
                df_cur["title"] = df_cur["title"].astype(str).str.strip()
                df_cur["category"] = df_cur["category"].fillna("General").astype(str).str.strip()
                df_cur["description"] = df_cur["description"].fillna("").astype(str).str.strip()
                df_cur["skill"] = df_cur["skill"].astype(str).str.strip()
                df_cur["skills_covered"] = df_cur["skills_covered"].fillna(df_cur["skill"]).astype(str).str.strip()
                df_cur["level"] = pd.to_numeric(df_cur["level"], errors="coerce").fillna(1).astype(int)
                df_cur["hours"] = pd.to_numeric(df_cur["hours"], errors="coerce").fillna(10.0).astype(float)
                df_cur["cost"] = pd.to_numeric(df_cur["cost"], errors="coerce").fillna(0.0).astype(float)
                df_cur["learning_objectives"] = df_cur["learning_objectives"].fillna("").astype(str).str.strip()
                df_cur["recommended_roles"] = df_cur["recommended_roles"].fillna("").astype(str).str.strip()
                df_cur["source_status"] = "Curated Sample Course"

                def _clean_cur_prereq(val: Any) -> Optional[str]:
                    if val is None or pd.isna(val):
                        return None
                    s = str(val).strip().upper()
                    return None if s in {"", "-", "NONE", "NULL", "NAN", "N/A", "<NA>"} else s

                cleaned_cur_prereqs = [_clean_cur_prereq(v) for v in df_cur["prerequisite_id"].tolist()]
                df_cur["prerequisite_id"] = pd.Series(cleaned_cur_prereqs, index=df_cur.index, dtype=object)
                # Ensure zero ID collision with official courses.csv
                official_ids = set(self.courses_df["course_id"].tolist()) if not self.courses_df.empty else set()
                df_cur = df_cur[~df_cur["course_id"].isin(official_ids)]
                self.curated_courses_df = df_cur.drop_duplicates(subset=["course_id"], keep="first").reset_index(drop=True)
                files_status["curated_courses_catalog.csv"] = {
                    "loaded": True,
                    "rows": len(self.curated_courses_df),
                    "optional": True,
                    "path": str(curated_path),
                }
            except Exception as exc:
                warnings.append(f"curated_courses_catalog.csv warning: {exc}")
                files_status["curated_courses_catalog.csv"] = {"loaded": False, "optional": True, "error": str(exc)}
        else:
            self.curated_courses_df = pd.DataFrame()

        # Cross-dataset relationship checks
        if not self.courses_df.empty:
            known_ids = set(self.courses_df["course_id"])
            for _, row in self.courses_df.iterrows():
                prereq = row["prerequisite_id"]
                if prereq is not None and not pd.isna(prereq):
                    prereq_str = str(prereq).strip().upper()
                    if prereq_str and prereq_str not in {"NONE", "NAN", "<NA>", "-"} and prereq_str not in known_ids:
                        warnings.append(
                            f"Course {row['course_id']} references unknown prerequisite_id '{prereq_str}'"
                        )

        if not self.competency_df.empty and not self.courses_df.empty:
            course_skills = set(self.courses_df["skill"].str.lower())
            for skill in self.competency_df["skill"].unique():
                if skill.lower() not in course_skills:
                    warnings.append(
                        f"Competency skill '{skill}' currently has no courses in courses.csv"
                    )

        self.validation_report = DataValidationReport(
            valid=len(errors) == 0,
            files_status=files_status,
            warnings=warnings,
            errors=errors,
        )
        return self.validation_report

    # Convenience helpers used by tools and retriever
    def list_employees(self) -> List[str]:
        emp_ids = set(self.employee_skills_df["employee_id"].tolist()) if not self.employee_skills_df.empty else set()
        if not self.completed_courses_df.empty:
            emp_ids.update(self.completed_courses_df["employee_id"].tolist())
        return sorted(emp_ids)

    def list_roles(self) -> List[str]:
        if self.competency_df.empty:
            return []
        return list(dict.fromkeys(self.competency_df["role"].tolist()))

    def get_employee_skills(self, employee_id: str) -> Dict[str, int]:
        eid = employee_id.strip().upper()
        if self.employee_skills_df.empty:
            return {}
        sub = self.employee_skills_df[self.employee_skills_df["employee_id"] == eid]
        return {row["skill"]: int(row["proficiency"]) for _, row in sub.iterrows()}

    def get_completed_courses(self, employee_id: str) -> List[str]:
        eid = employee_id.strip().upper()
        if self.completed_courses_df.empty:
            return []
        sub = self.completed_courses_df[self.completed_courses_df["employee_id"] == eid]
        if sub.empty:
            return []
        raw = str(sub.iloc[0]["completed_courses"])
        return [c.strip().upper() for c in raw.split(",") if c.strip()]

    def get_enriched_catalog(self, include_curated: bool = True) -> List[Dict[str, Any]]:
        """Return official courses (with derived metadata) and optionally curated supplemental courses."""
        official_category_map = {
            "Python": "Programming",
            "SQL": "Data & AI",
            "Excel": "Data & AI",
            "Data Visualisation": "Data & AI",
            "Statistics": "Data & AI",
            "Requirements Gathering": "Professional Skills",
            "Communication": "Professional Skills",
        }
        # Map skill -> roles from competency_matrix.xlsx
        skill_roles: Dict[str, List[str]] = {}
        if not self.competency_df.empty:
            for _, r in self.competency_df.iterrows():
                skill_roles.setdefault(str(r["skill"]).lower(), []).append(str(r["role"]))

        items: List[Dict[str, Any]] = []
        if not self.courses_df.empty:
            for _, row in self.courses_df.iterrows():
                sk = str(row["skill"])
                lvl = int(row["level"])
                roles_list = list(dict.fromkeys(skill_roles.get(sk.lower(), ["Data Analyst", "Business Analyst"])))
                prereq = row["prerequisite_id"]
                clean_prereq = None if prereq is None or pd.isna(prereq) else str(prereq).strip().upper()
                items.append(
                    {
                        "course_id": str(row["course_id"]),
                        "title": str(row["title"]),
                        "category": official_category_map.get(sk, "Corporate Core"),
                        "description": f"Officially approved corporate course building {sk} proficiency at Level {lvl}.",
                        "skill": sk,
                        "skills_covered": [sk],
                        "level": lvl,
                        "hours": float(row["hours"]),
                        "cost": float(row["cost"]),
                        "prerequisite_id": clean_prereq,
                        "learning_objectives": [
                            f"Build Level {lvl} capability in {sk}",
                            f"Complete {float(row['hours']):g} hours of structured corporate training",
                        ],
                        "recommended_roles": roles_list,
                        "source_status": "Official Corporate Catalogue",
                        "is_official": True,
                    }
                )

        if include_curated and not self.curated_courses_df.empty:
            for _, row in self.curated_courses_df.iterrows():
                prereq = row["prerequisite_id"]
                clean_prereq = None if prereq is None or pd.isna(prereq) else str(prereq).strip().upper()
                items.append(
                    {
                        "course_id": str(row["course_id"]),
                        "title": str(row["title"]),
                        "category": str(row["category"]),
                        "description": str(row["description"]),
                        "skill": str(row["skill"]),
                        "skills_covered": [s.strip() for s in str(row["skills_covered"]).split(",") if s.strip()],
                        "level": int(row["level"]),
                        "hours": float(row["hours"]),
                        "cost": float(row["cost"]),
                        "prerequisite_id": clean_prereq,
                        "learning_objectives": [
                            s.strip() for s in str(row["learning_objectives"]).split(";") if s.strip()
                        ],
                        "recommended_roles": [
                            s.strip() for s in str(row["recommended_roles"]).split(",") if s.strip()
                        ],
                        "source_status": "Curated Sample Course",
                        "is_official": False,
                    }
                )
        return items


_DATA_STORE: Optional[DataStore] = None


def get_data_store(reload: bool = False) -> DataStore:
    global _DATA_STORE
    if _DATA_STORE is None or reload:
        _DATA_STORE = DataStore()
    return _DATA_STORE
