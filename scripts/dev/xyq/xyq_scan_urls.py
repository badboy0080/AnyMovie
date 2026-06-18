# -*- coding: utf-8 -*-
import json, re, sys
sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import api_post, parse_response, GET_THREAD_PATH

thread_id = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
run_id = "skill_05dfd073-bd7f-443b-a7e5-6c889d384c9e"
resp = api_post(GET_THREAD_PATH, {"thread_id": thread_id, "run_id": run_id, "after_seq": 0})
data = parse_response(resp)
run = data.get("thread", {}).get("run_list", [{}])[0]

# save full run
with open(r"g:\AICoding\网页设计Test\xyq_output\keju_run_full.json", "w", encoding="utf-8") as f:
    json.dump(run, f, ensure_ascii=False, indent=2)

sub_types = {}
urls = set()
for entry in run.get("entry_list") or []:
    s = json.dumps(entry, ensure_ascii=False)
    urls.update(re.findall(r"https?://[^\s\"'\\)>]+", s))
    for key in ("message", "artifact"):
        obj = entry.get(key)
        if not obj: continue
        for block in obj.get("content") or []:
            st = block.get("sub_type") or block.get("type") or "?"
            sub_types[st] = sub_types.get(st, 0) + 1

print("sub_types:", json.dumps(sub_types, ensure_ascii=False, indent=2))
print("urls:", len(urls))
for u in sorted(urls):
    print(u)
