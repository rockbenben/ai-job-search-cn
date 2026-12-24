"""Local contracts for the rank checklist and its auto caller."""
import re


def section(text, *terms):
    blocks = re.split(r"(?m)^#{1,6}[ \t]+[^\n]*\n", text)
    matches = [b for b in blocks if all(term in b for term in terms)]
    if len(matches) != 1:
        raise ValueError(f"{terms}: expected one section, found {len(matches)}")
    return matches[0].replace("*", "").replace("`", "")


def per_batch(text):
    block = section(text, "job-rank.md", "score.py")
    if not re.search(r"(?:每(?:一)?批|逐批|各批|按批次)", block):
        raise ValueError("missing per-batch cadence")
    if re.search(r"(?:无需|不必|不再|不要|禁止)(?:每一?批|逐批)|(?<!不是)(?:整个 auto |全程|最后|收尾)只跑一次", block):
        raise ValueError("one-off execution")
    return block


def validate_batch_links(auto, rank):
    """If the caller includes step numbers, they must resolve to the correct operations."""
    block = per_batch(auto)
    steps = re.split(r"(?m)^##\s+Step\s+(\d+(?:\.\d+)?)\b", rank)
    for number, instruction in re.findall(r"Step\s+(\d+(?:\.\d+)?)\b([^。；，\n]*)", block):
        body, = [body for key, body in zip(steps[1::2], steps[2::2]) if key == number]
        if re.search("选批|选岗|选取|选择", instruction):
            if "--auto" not in body or "--all" not in body:
                raise ValueError("selection reference does not resolve to input modes")
        else:
            checklist(body)
        item = re.search(r"第\s*(\d+[a-z]?)\s*项", instruction)
        if item:
            items = re.split(r"(?m)^[ \t]*(?:\*\*)?(\d+[a-z]?)\.\s+", body)
            target, = [b for k, b in zip(items[1::2], items[2::2]) if k == item[1]]
            checklist(target)


def rank_payload(text):
    block, = [b for b in re.findall(r"(?ms)^```json\s*\n(.*?)^```", text)
              if all(f'"{field}"' in b for field in ("hard_gates", "gate_fail_reason", "scores"))]
    return block


def writeback(text):
    return section(text, "validate_evaluations.py", "rank_score", "rank_date", "rank_breakdown")


def breakdown_example(text):
    import json
    block, = [b for b in re.findall(r"(?ms)^```json\s*\n(.*?)^```", text)
              if re.search(r'"rank_breakdown"\s*:\s*\{', b)]
    return json.loads(block)["rank_breakdown"]


def queue_note(block, command):
    commands = re.split(r"(?m)^[ \t]*python tools/", block)
    note, = [s for s in commands[1:] if re.match(re.escape(command) + r"(?=\s|$)", s)]
    return re.sub(r"\s+", " ", note[len(command):].replace("*", "").replace("`", "")).strip()


def reread_stamp(text):
    pattern = r"重跑日期[：:]\s*YYYY-MM-DD"
    stamps = re.findall(pattern, text)
    if not stamps:
        raise AssertionError("Missing machine-readable rerun date")
    return stamps[0].replace("YYYY-MM-DD", "2030-01-01")


def checklist(text):
    blocks = re.findall(r"(?ms)^[ \t]*```[^\n]*\n(.*?)^[ \t]*```", text)
    block, = [b for b in blocks if "audit_pipeline.py --only" in b and "score.py" in b]
    return [ln.split("#")[0].strip() for ln in block.splitlines()
            if ln.strip().startswith("python tools/")]
