"""Knowledge entries for a model call (plan section 2; knowledge/README.md, "How entries reach the model").

Which entries a call loads is the table below, a copy of the plan's column. Only the rules part of
an entry is sent: the sections "Examples", "Changed from the sources" and "Sources" are dropped
(provenance for people, and examples that would pull the wording toward a generic voice).
The text is the same for every call of one kind, so it sits first in the system prompt and is cached.
"""
import re

from core.shop import ROOT

KNOWLEDGE_DIR = ROOT / "knowledge"
LOADS = {
    "write_timed_message": ("agent-standards", "new-lead-follow-up", "consent-and-opt-out"),
    "reply": ("agent-standards", "conversation-handling", "consent-and-opt-out", "grooming-basics"),
    "simulator": (),
    "tagger": (),
    "tag_list": (),
    "review": ("agent-standards",),
    "ask": ("agent-standards", "new-lead-follow-up", "conversation-handling", "consent-and-opt-out"),
}
DROPPED_SECTIONS = ("Examples", "Changed from the sources", "Sources")
_HEADING = re.compile(r"^## (.+)$", re.MULTILINE)


def rules_part(text: str) -> str:
    """An entry without the dropped sections. A section runs from its `## ` heading to the next one."""
    marks = [(m.start(), m.group(1)) for m in _HEADING.finditer(text)]
    if not marks:
        return text.strip()
    keep = [text[:marks[0][0]]]
    for i, (start, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        if not title.strip().startswith(DROPPED_SECTIONS):
            keep.append(text[start:end])
    return "".join(keep).strip()


def load(call: str) -> str:
    """The rules part of every entry this call loads, in the table's order. '' when it loads none."""
    parts = []
    for name in LOADS[call]:
        parts.append(f"<knowledge entry=\"{name}\">\n{rules_part((KNOWLEDGE_DIR / (name + '.md')).read_text())}\n</knowledge>")
    return "\n\n".join(parts)
