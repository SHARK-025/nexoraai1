from __future__ import annotations

from typing import Any

EMPLOYEES: list[dict[str, Any]] = [
    {
        "employee_id": "EMP-1042",
        "name": "Rahul Sharma",
        "department": "Engineering",
        "title": "Senior Software Engineer",
        "email": "rahul.sharma@company.example",
        "manager": "Rachel Meyer (Dept Manager)",
    },
    {
        "employee_id": "EMP-1008",
        "name": "Maya Lin",
        "department": "Engineering",
        "title": "Staff Frontend Engineer",
        "email": "maya.lin@company.example",
        "manager": "Rachel Meyer (Dept Manager)",
    },
    {
        "employee_id": "EMP-1015",
        "name": "Jordan Patel",
        "department": "Design",
        "title": "Senior Product Designer",
        "email": "jordan.patel@company.example",
        "manager": "Hannah Kim (Design Manager)",
    },
    {
        "employee_id": "EMP-1021",
        "name": "Priya Nair",
        "department": "Engineering",
        "title": "Platform SRE Lead",
        "email": "priya.nair@company.example",
        "manager": "Rachel Meyer (Dept Manager)",
    },
    {
        "employee_id": "EMP-1033",
        "name": "Alex Rivera",
        "department": "Marketing",
        "title": "Growth Lead",
        "email": "alex.rivera@company.example",
        "manager": "Sofia Chen (Marketing Manager)",
    },
    {
        "employee_id": "EMP-1049",
        "name": "Sam Lee",
        "department": "Marketing",
        "title": "Content Strategist",
        "email": "sam.lee@company.example",
        "manager": "Sofia Chen (Marketing Manager)",
    },
    {
        "employee_id": "EMP-1055",
        "name": "Rachel Meyer",
        "department": "Engineering",
        "title": "Department Manager",
        "email": "rachel.meyer@company.example",
        "manager": "Elena Vance (CFO)",
    },
    {
        "employee_id": "EMP-1062",
        "name": "David Morales",
        "department": "Finance",
        "title": "Finance Controller",
        "email": "david.morales@company.example",
        "manager": "Elena Vance (CFO)",
    },
    {
        "employee_id": "EMP-1070",
        "name": "Elena Vance",
        "department": "Finance",
        "title": "Chief Financial Officer",
        "email": "elena.vance@company.example",
        "manager": "Board / CEO",
    },
]


def lookup_employee(name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    norm = name.strip().lower()
    for emp in EMPLOYEES:
        if emp["name"].lower() == norm:
            return emp
    for emp in EMPLOYEES:
        if norm in emp["name"].lower() or emp["name"].lower().split()[0] == norm.split()[0]:
            return emp
    return None
