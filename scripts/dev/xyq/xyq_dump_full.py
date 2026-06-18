# -*- coding: utf-8 -*-
import json
import sys

sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import api_post, parse_response, GET_THREAD_PATH

thread_id = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
run_id = "skill_05dfd073-bd7f-443b-a7e5-6c889d384c9e"
resp = api_post(GET_THREAD_PATH, {"thread_id": thread_id, "run_id": run_id, "after_seq": 0})
data = parse_response(resp)
run = data.get("thread", {}).get("run_list", [{}])[0]

entries = run.get("entry_list") or []
last3 = entries[-3:]
with open(r"g:\AICoding\网页设计Test\xyq_raw_last.json", "w", encoding="utf-8") as f:
    json.dump(last3, f, ensure_ascii=False, indent=2)

# find any string containing 分镜
hits = []
for entry in entries:
    s = json.dumps(entry, ensure_ascii=False)
    if "分镜" in s or "S1" in s:
        hits.append(entry)

with open(r"g:\AICoding\网页设计Test\xyq_storyboard_hits.json", "w", encoding="utf-8") as f:
    json.dump(hits, f, ensure_ascii=False, indent=2)
print("hits", len(hits), "entries", len(entries), "state", run.get("state"))
