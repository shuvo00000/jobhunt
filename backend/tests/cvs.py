"""Invented CVs in two layouts, as Word and PDF files."""

import io

from docx import Document
from fpdf import FPDF

MODERN = """Amira Khan
London | amira.khan@example.test | 07700 900123 | github.com/amirak
PROFILE
Computer science graduate who enjoys building backend services.
EDUCATION
BSc (Hons) Computer Science, University of Example  Sep 2023 - Jun 2026
First Class Honours. Modules: Algorithms, Databases
A-levels: Maths A, Physics B, Example College 2023
WORK EXPERIENCE
Software Engineering Intern | Acme Ltd | Jun 2025 to Sep 2025
* Built a REST API in Python and FastAPI used by 3 internal teams
Barista, Corner Cafe, London
Oct 2023 - May 2025
* Served customers and trained two new starters
PROJECTS
Trip Planner | React, TypeScript, PostgreSQL
* Web app that suggests routes and stores them for each user
Chess Engine (C++)
* Minimax search with alpha-beta pruning
TECHNICAL SKILLS
Languages: Python, C++, SQL
CERTIFICATIONS
AWS Certified Cloud Practitioner (2025)
INTERESTS
Climbing, chess"""

PLAIN = """Curriculum Vitae
JOHN SMITH
Email: john@example.test  Phone: +44 7700 900456
Personal Statement
Motivated IT graduate looking for a support role.
Employment History
Helpdesk Technician
Example Services
January 2024 to Present
Resolved around 30 tickets a week and supported Active Directory for two offices.
Wrote PowerShell scripts to set up new laptops.
Volunteer IT Tutor at Age Example
2022 - 2023
Taught older people to use tablets safely.
Education and Training
MSc Cyber Security - Example Metropolitan University - 2024 - Merit
BEng in Electronic Engineering
Example State College
2019 - 2023
2:1
Key Skills
Troubleshooting; PowerShell"""


def word(text: str) -> bytes:
    document = Document()
    for line in text.split("\n"):
        document.add_paragraph(line.removeprefix("* "), style="List Bullet" if line.startswith("* ") else None)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def pdf(text: str) -> bytes:
    file = FPDF()
    file.set_font("helvetica", size=10)
    file.add_page()
    for line in text.split("\n"):
        file.multi_cell(0, 5, line, align="L", new_x="LMARGIN", new_y="NEXT")
    return bytes(file.output())
