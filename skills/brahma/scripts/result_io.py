"""One boundary for naked, string, and Workflow-wrapped review results."""
import argparse
import hashlib
import json
from pathlib import Path

FINDING_SECTIONS = ("confirmed", "design_questions", "refuted", "inconclusive", "suppressed", "cap_excluded")


def checksum(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def identify_findings(result):
    if "confirmed" not in result:
        return
    meta = result.get("meta", {})
    if not meta.get("input_id"):
        return  # legacy reports retain their original numbering
    counts = {}
    seen = set()
    for section in FINDING_SECTIONS:
        for item in result.get(section, []):
            if result.get("schema") == "brahma-review-v2":
                finding_id = item.get("finding_id")
                if not isinstance(finding_id, str) or not finding_id.startswith("F-") or finding_id in seen:
                    raise ValueError("each current finding needs a unique preassigned ID")
                seen.add(finding_id)
                continue
            fingerprint = checksum([meta["input_id"], *(
                item.get(k) for k in ("dimension", "file", "lines", "title", "original_claim")
            ), item.get("original_claim") or item.get("claim")])
            counts[fingerprint] = counts.get(fingerprint, 0) + 1
            ordinal = counts[fingerprint]
            item["finding_id"] = "F-" + checksum([fingerprint, ordinal])[:20]


def normalize_result(value):
    for _ in range(4):
        if isinstance(value, str):
            value = json.loads(value)
        elif isinstance(value, dict) and 'result' in value and not {'confirmed', 'criteria'} & value.keys():
            value = value['result']
        else:
            break
    if (not isinstance(value, dict) or ("confirmed" in value) == ("criteria" in value)):
        raise ValueError('Expected a review or judge result, not a tool envelope')
    for key in ('confirmed', 'refuted', 'inconclusive', 'criteria', 'suppressed', 'design_questions', 'cap_excluded'):
        if key in value and (not isinstance(value[key], list) or any(not isinstance(x, dict) for x in value[key])):
            raise ValueError('%s must be an array of objects' % key)
    for key in ('meta', 'numbers', 'coverage'):
        if key in value and not isinstance(value[key], dict):
            raise ValueError('%s must be an object' % key)
    if value.get("schema") == "brahma-review-v2" and (
        not value.get("meta", {}).get("input_id")
        or any(section not in value for section in FINDING_SECTIONS)
        or value.get("coverage", {}).get("reconciled") is not True
    ):
        raise ValueError("current review requires pinned input and reconciled finding sections")
    if "criteria" in value and value.get("meta", {}).get("protocol") == "pinned":
        if (not value["meta"].get("input_id") or not value["criteria"] or type(value.get("pass")) is not bool
                or not isinstance(value.get("protocol_errors"), list) or not isinstance(value.get("unrequested"), list)):
            raise ValueError("current judgment requires pinned input and criterion, protocol and scope evidence")
    identify_findings(value)
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    result = normalize_result(json.loads(Path(args.input).read_text(encoding='utf-8')))
    Path(args.out).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
