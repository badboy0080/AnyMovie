# -*- coding: utf-8 -*-
import json
import re
import sys
import time

sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import get_thread, extract_entries_from_run

thread_id = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
run_id = "skill_05dfd073-bd7f-443b-a7e5-6c889d384c9e"
after_seq = 0
url_pattern = re.compile(r"https?://[^\s\"'\\]>]+")

result = {"urls": [], "texts": [], "status": "running"}

for i in range(30):
    run = get_thread(thread_id, run_id=run_id, after_seq=after_seq)
    entries = extract_entries_from_run(run)
    status = run.get("status") or run.get("run_status") or "unknown"
    result["status"] = status
    print(f"poll {i+1}: status={status}, new={len(entries)}", flush=True)

    for e in entries:
        content = e.get("content", "")
        if isinstance(content, list):
            for block in content:
                data = block.get("data", "")
                sub = block.get("sub_type", "")
                if isinstance(data, str):
                    try:
                        d = json.loads(data)
                        if "content" in d:
                            result["texts"].append(d["content"][:500])
                        for k in ("url", "video_url", "download_url"):
                            if k in d and d[k]:
                                result["urls"].append(d[k])
                    except json.JSONDecodeError:
                        result["urls"].extend(url_pattern.findall(data))
                elif isinstance(data, dict):
                    for k in ("url", "video_url", "download_url"):
                        if k in data and data[k]:
                            result["urls"].append(data[k])
                if sub and "artifact" in sub.lower():
                    result["texts"].append(str(block)[:300])
        elif isinstance(content, str):
            result["urls"].extend(url_pattern.findall(content))
            result["texts"].append(content[:500])

    after_seq += len(entries)

    if result["urls"] and status in ("succeeded", "completed", "success", "done"):
        break
    if status in ("failed", "error", "cancelled", "canceled"):
        result["error"] = run
        break
    time.sleep(10)

result["after_seq"] = after_seq
result["urls"] = list(dict.fromkeys(result["urls"]))
with open(r"g:\AICoding\网页设计Test\xyq_poll_result.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False, indent=2))
