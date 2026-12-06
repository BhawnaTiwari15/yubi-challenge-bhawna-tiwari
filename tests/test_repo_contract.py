"""Guards the Yubi submission contract so a late edit cannot silently break it."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ["1. Problem Definition", "2. Solution Approach with usecase", "3. User Interface Design",
            "4. System Architecture & Technical Approach", "5. Invariants, Concurrency & Edge Conditions",
            "6. Empirical Benchmarks & Performance Metrics", "7. Trade-Off Analysis & Scalability Limits",
            "8. AI Assistance Audit Log (Mandatory)"]


def test_required_files_exist():
    for f in ("README.md", "SUBMISSION.md", "Dockerfile", "requirements.lock", "src", "tests"):
        assert (ROOT / f).exists(), f


def test_submission_word_limit_and_sections():
    text = (ROOT / "SUBMISSION.md").read_text()
    assert len(text.split()) <= 800, f"SUBMISSION.md has {len(text.split())} words (limit 800)"
    for header in ("Submission Header:", "Candidate Name:", "Institution & Roll Identifier:",
                   "GitHub Repository Link:", "Target Commit Hash:"):
        assert header in text
    positions = [text.index(s) for s in SECTIONS]
    assert positions == sorted(positions), "sections out of order"


def test_dependencies_pinned():
    for line in (ROOT / "requirements.lock").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            assert "==" in line, f"unpinned dependency: {line}"
