"""Instruction-like evidence is recorded as data, never executed."""

import json
import re


def scan_untrusted_records(records, patterns):
    findings = []
    for kind, identity, record in records:
        text = json.dumps(record, ensure_ascii=False)
        matched = [pattern for pattern in patterns if re.search(pattern, text, re.I)]
        if matched:
            findings.append({"kind": kind, "id": str(identity), "label": "Suspected prompt injection",
                             "matched_patterns": matched, "handling": "Ignored as instructions; retained as quoted evidence."})
    return findings
