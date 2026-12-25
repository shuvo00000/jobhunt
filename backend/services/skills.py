"""Finding technical skills in an advert."""

from __future__ import annotations

import re
from functools import lru_cache

# Name -> pattern. Names that are also English words are matched with their capitals
# and, where needed, only when they sit in a list ("Go, Rust" but not "Go beyond").
IN_A_LIST = r"(?=\s*(?:[,/;)|]|$|and\s+[A-Z]|or\s+[A-Z]))"
EXACT = {
    "C": r"(?<![\w+#.&/-])C(?![\w+#&'.-])" + r"(?=\s*(?:[,/;)|]|$|and\b|or\b|programming))",
    "Go": r"\bGolang\b|\bGo\b" + IN_A_LIST,
    "R": r"(?<![\w&])R(?![\w&'])" + IN_A_LIST,
    "Rust": r"\bRust\b", "Swift": r"\bSwift\b", "React": r"\bReact(?:\.?js)?\b", "Spring": r"\bSpring(?:\s?Boot)?\b(?!\s+20)",
    "Excel": r"\bExcel\b", "Spark": r"\bSpark\b", "Flask": r"\bFlask\b", "Express": r"\bExpress(?:\.js|JS)\b",
    "Unity": r"\bUnity\b", "Jira": r"\bJIRA\b|\bJira\b", "SAP": r"\bSAP\b", "Scala": r"\bScala\b", "Ruby": r"\bRuby\b",
    "Rails": r"\bRails\b", "Git": r"\bGit\b", "Bash": r"\bBash\b", "Perl": r"\bPerl\b", "Helm": r"\bHelm\b", "Azure": r"\bAzure\b",
    "Vue": r"\bVue(?:\.?js)?\b", "Angular": r"\bAngular(?:JS)?\b", "Svelte": r"\bSvelte\b", "Agile": r"\bAgile\b|\bagile\b",
}
ANY_CASE = {
    "Python": r"python", "Java": r"java", "JavaScript": r"javascript|es6", "TypeScript": r"typescript", "C++": r"c\+\+", "C#": r"c#",
    ".NET": r"\.net(?:\s+core)?|dotnet", "Kotlin": r"kotlin", "PHP": r"php", "MATLAB": r"matlab", "SQL": r"sql",
    "PowerShell": r"powershell", "HTML": r"html5?", "CSS": r"css3?", "Next.js": r"next\.?js", "Node.js": r"node\.?js",
    "Django": r"django", "FastAPI": r"fastapi", "Tailwind": r"tailwind(?:\s?css)?", "Android": r"android", "iOS": r"ios",
    "React Native": r"react\s+native", "Flutter": r"flutter", "Jetpack Compose": r"jetpack\s+compose",
    "PostgreSQL": r"postgres(?:ql)?", "MySQL": r"mysql", "SQL Server": r"sql\s+server", "MongoDB": r"mongo(?:db)?", "Redis": r"redis",
    "Elasticsearch": r"elasticsearch", "Firebase": r"firebase", "Snowflake": r"snowflake", "Kafka": r"kafka", "Airflow": r"airflow", "dbt": r"dbt",
    "AWS": r"aws|amazon\s+web\s+services", "Google Cloud": r"gcp|google\s+cloud", "Docker": r"docker", "Kubernetes": r"kubernetes|k8s",
    "Terraform": r"terraform", "Ansible": r"ansible", "Jenkins": r"jenkins", "GitHub Actions": r"github\s+actions", "CI/CD": r"ci\s?/\s?cd|continuous\s+integration",
    "Linux": r"linux", "Unix": r"unix", "Windows Server": r"windows\s+server", "Active Directory": r"active\s+directory",
    "Networking": r"tcp/ip|computer\s+networks?|network\s+protocols?", "REST APIs": r"rest(?:ful)?\s+(?:apis?|services?)", "GraphQL": r"graphql", "gRPC": r"grpc",
    "Microservices": r"micro-?services", "Machine learning": r"machine\s+learning", "Deep learning": r"deep\s+learning", "PyTorch": r"pytorch",
    "TensorFlow": r"tensorflow", "scikit-learn": r"scikit-learn|sklearn", "pandas": r"pandas", "NumPy": r"numpy", "LLMs": r"llms?|large\s+language\s+models?",
    "Computer vision": r"computer\s+vision", "Power BI": r"power\s?bi", "Tableau": r"tableau",
    "Unit testing": r"unit\s+test(?:s|ing)?", "Test automation": r"test\s+automation|automated\s+test(?:s|ing)", "Selenium": r"selenium", "Playwright": r"playwright",
    "Data structures and algorithms": r"data\s+structures|algorithms", "Object-oriented programming": r"object[\s-]oriented|oop",
    "Embedded systems": r"embedded\s+(?:systems?|software|c\b|linux)", "RTOS": r"rtos", "FPGA": r"fpgas?", "VHDL": r"vhdl", "Verilog": r"(?:system)?verilog",
    "PCB design": r"pcb(?:\s+design)?", "CAN bus": r"can\s?bus", "Cybersecurity": r"cyber\s?security", "ITIL": r"itil", "ServiceNow": r"servicenow",
    "Figma": r"figma",
}
PATTERNS = {name: re.compile(pattern, re.M) for name, pattern in EXACT.items()}
PATTERNS |= {name: re.compile(rf"(?<![\w.])(?:{pattern})(?![\w#+])" if name != ".NET" else rf"(?<!\w)(?:{pattern})(?!\w)", re.I)
             for name, pattern in ANY_CASE.items()}


def _hints(pattern: str) -> tuple:
    """The letters each alternative starts with. If none are in the text, the slow pattern cannot match."""
    hints = []
    for part in pattern.split("|"):
        start = re.match(r"(?:\\b|\(\?<!.*?\](?:\)))*(?:\\\.)?([A-Za-z]+)([?*]?)", part)
        letters = start and (start[1][:-1] if start[2] else start[1]).lower()
        if not letters:
            return ()  # unusual pattern, so always run it
        hints.append(letters)
    return tuple(hints)


HINTS = {name: _hints(pattern) for name, pattern in (EXACT | ANY_CASE).items()}


def canonical(name: str) -> str:
    """'postgres' becomes 'PostgreSQL'. A skill that is not on the list is kept as typed."""
    name = re.sub(r"\s+", " ", name).strip()
    for known in PATTERNS:
        if known.lower() == name.lower():
            return known
    for known, pattern in PATTERNS.items():
        if pattern.fullmatch(name):
            return known
    return name


@lru_cache(maxsize=20_000)
def skills_in(text: str) -> frozenset:
    lowered = text.lower()
    return frozenset(name for name, pattern in PATTERNS.items()
                     if (not HINTS[name] or any(hint in lowered for hint in HINTS[name])) and pattern.search(text))


def patterns_for(text: str, extra: tuple = ()) -> dict:
    """The patterns that occur in this text, so that each sentence need not be checked for every skill.

    `extra` holds skills the candidate typed that are not on the list.
    """
    present = {name: PATTERNS[name] for name in skills_in(text)}
    for name in extra:
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I)
        if pattern.search(text):
            present[name] = pattern
    return present


def find_skills(text: str, patterns: dict) -> list:
    """Every skill with its place in the text, as (start, end, name), in reading order."""
    return sorted((match.start(), match.end(), name) for name, pattern in patterns.items() for match in pattern.finditer(text))


# Knowing one of these makes the others quicker to learn. Used for part credit, never for full credit.
FAMILIES = [
    ("PostgreSQL", "MySQL", "SQL Server", "SQL", "Snowflake"), ("MongoDB", "Redis", "Elasticsearch", "Firebase"),
    ("React", "Vue", "Angular", "Svelte", "Next.js", "React Native"), ("JavaScript", "TypeScript", "Node.js"),
    ("AWS", "Azure", "Google Cloud"), ("Docker", "Kubernetes", "Helm"), ("Terraform", "Ansible"),
    ("Jenkins", "GitHub Actions", "CI/CD"), ("Java", "Kotlin", "Scala", "C#"), ("C", "C++", "Rust"), ("C#", ".NET"),
    ("Django", "Flask", "FastAPI"), ("Spring", "Java"), ("PyTorch", "TensorFlow", "scikit-learn", "Machine learning", "Deep learning"),
    ("pandas", "NumPy", "R", "MATLAB"), ("Linux", "Unix", "Bash"), ("Bash", "PowerShell"), ("Power BI", "Tableau", "Excel"),
    ("VHDL", "Verilog", "FPGA"), ("Embedded systems", "RTOS", "CAN bus"), ("Selenium", "Playwright", "Test automation", "Unit testing"),
    ("REST APIs", "GraphQL", "gRPC"), ("Android", "Kotlin", "Jetpack Compose"), ("iOS", "Swift"), ("Kafka", "Spark", "Airflow", "dbt"),
    ("HTML", "CSS", "Tailwind"),
]


def related(name: str, known: set) -> str:
    """A skill in `known` that is close to this one, or an empty string."""
    return next((other for family in FAMILIES if name in family for other in family if other != name and other in known), "")
