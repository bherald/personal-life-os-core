# An ontology walkthrough with two example records

An ontology describes how records can relate to each other. In this example, a report can cite a specific revision of an archive passage. You can open the passage, check its revision and see whether an AI-suggested connection was saved.

This standalone Python 3 example uses synthetic data and an in-memory store. It illustrates the record contract without requiring a PLOS installation, model, network connection or credentials.

Run the following from a shell:

```bash
python3 - <<'PY'
from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Passage:
    record_id: str
    edition: str
    text: str

    @property
    def digest(self):
        return sha256(self.text.encode("utf-8")).hexdigest()


passage = Passage("archive:harbor", "example-2025", "The ferry leaves at noon.")
source_pin = passage.record_id, passage.edition, passage.digest
relationship = ("report", "cites", "archive_passage")
proposals = {}
counts = {"reads": 0, "append attempts": 0, "proposals added": 0, "failures": 0}


def read_passage(pin):
    if pin != (passage.record_id, passage.edition, passage.digest):
        counts["failures"] += 1
        raise ValueError("The saved source revision does not match")
    counts["reads"] += 1
    return passage.text


def append_proposal(report_id, relation, pin):
    counts["append attempts"] += 1
    if relation != relationship:
        counts["failures"] += 1
        raise ValueError("The relationship is outside this ontology")
    if pin != (passage.record_id, passage.edition, passage.digest):
        counts["failures"] += 1
        raise ValueError("The saved source revision does not match")
    key = report_id, relation, pin
    if key not in proposals:
        proposals[key] = {"origin": "ai_suggestion", "status": "pending_review"}
        counts["proposals added"] += 1
    return proposals[key]


print(read_passage(source_pin))
first = append_proposal("report:daily", relationship, source_pin)
assert append_proposal("report:daily", relationship, source_pin) is first
print(first)
print(counts)
PY
```

The example prints the ferry passage, a pending AI suggestion, and one read, two append attempts, one saved proposal and zero failures. The second attempt returns the existing suggestion. Change the edition in the saved source pin to see the read reject a revision mismatch.

Keeping the source revision and proposal status lets a reviewer reopen the evidence and decide whether the connection is useful. A saved suggestion stays separate from the source record.

[Read the field notes from the PLOS ontology pilot](article.md).
