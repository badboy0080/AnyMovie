# -*- coding: utf-8 -*-
import json
import re
import sys

sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import get_thread, extract_entries_from_run

thread_id = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
run_id = "skill_05dfd073-bd7f-443b-a7e5-6c889d384c9e"

run = get_thread(thread_id, run_id=run_id, after_seq=0)
entries = extract_entries_from_run(run)

out = {
    "run_state": run.get("state"),
    "fail_reason": run.get("fail_reason"),
    "entry_count": len(run.get("entry_list") or []),
    "messages_summary": [],
    "urls": [],
}

url_pattern = re.compile(r"https?://[^\s\"'\\]>]+")

for e in entries:
    role = e.get("role")
    content = e.get("content", [])
    summary = {"role": role, "blocks": []}
    if isinstance(content, list):
        for block in content:
            sub = block.get("sub_type") or block.get("type")
            data = block.get("data", "")
            text = ""
            if isinstance(data, str):
                try:
                    d = json.loads(data)
                    text = d.get("content") or d.get("text") or d.get("title") or json.dumps(d, ensure_ascii=False)[:400]
                    for k in ("url", "video_url", "download_url"):
                        if d.get(k):
                            out["urls"].append(d[k])
                except json.JSONDecodeError:
                    text = data[:400]
                out["urls"].extend(url_pattern.findall(data))
            elif isinstance(data, dict):
                text = json.dumps(data, ensure_ascii=False)[:400]
                for k in ("url", "video_url", "download_url"):
                    if data.get(k):
                        out["urls"].append(data[k])
            summary["blocks"].append({"sub_type": sub, "text": text[:500]})
    out["messages_summary"].append(summary)

out["urls"] = list(dict.fromkeys(out["urls"]))
path = r"g:\AICoding\网页设计Test\xyq_status.json"
with open(path, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=2))
