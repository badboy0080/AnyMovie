# -*- coding: utf-8 -*-
import json
import re
import sys

sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import api_post, parse_response, GET_THREAD_PATH

thread_id = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
run_id = "skill_05dfd073-bd7f-443b-a7e5-6c889d384c9e"

resp = api_post(GET_THREAD_PATH, {
    "thread_id": thread_id,
    "run_id": run_id,
    "after_seq": 0,
})
data = parse_response(resp)
thread = data.get("thread", {})
run_list = thread.get("run_list", [])
run = run_list[0] if run_list else {}

url_pattern = re.compile(r"https?://[^\s\"'\\]>]+")
storyboards = []
sandbox_payloads = []
image_urls = []

def walk_block(block):
    sub = block.get("sub_type") or block.get("type") or ""
    raw = block.get("data", "")
    if isinstance(raw, dict):
        data = raw
    elif isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"raw": raw}
    else:
        data = {"raw": str(raw)}

    if "sandbox" in sub or sub == "biz/x_data_sandbox_file":
        sandbox_payloads.append({"sub_type": sub, "data": data})

    if isinstance(data, dict):
        if "shots" in data:
            storyboards.append(data)
        for k, v in data.items():
            if k in ("url", "video_url", "download_url", "image_url") and v:
                image_urls.append(v)
            if k == "shots" and isinstance(v, list):
                storyboards.append(data)
        if "user_intent" in data:
            sandbox_payloads.append({"sub_type": "user_intent", "data": data})

    raw_str = raw if isinstance(raw, str) else json.dumps(data, ensure_ascii=False)
    image_urls.extend(url_pattern.findall(raw_str))

for entry in run.get("entry_list") or []:
    for key in ("message", "artifact"):
        obj = entry.get(key)
        if not obj:
            continue
        content = obj.get("content") or []
        if isinstance(content, str):
            walk_block({"data": content})
            continue
        for block in content:
            walk_block(block)
            if block.get("tool_name"):
                walk_block({"data": block})

out = {
    "run_state": run.get("state"),
    "fail_reason": run.get("fail_reason"),
    "storyboards": storyboards,
    "sandbox_payloads": sandbox_payloads,
    "image_urls": list(dict.fromkeys(image_urls)),
    "web_thread_link": f"https://xyq.jianying.com/home?tab_name=integrated-agent&thread_id={thread_id}&agent_name=pippit_nest_agent",
}

path = r"g:\AICoding\网页设计Test\xyq_storyboard.json"
with open(path, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

# pretty print shots if found
if storyboards:
    for sb in storyboards:
        shots = sb.get("shots", [])
        print(f"STORYBOARD shots={len(shots)} ratio={sb.get('ratio')}")
        for i, s in enumerate(shots, 1):
            print(f"\n--- 分镜 {i} ---")
            for k in ("title", "duration", "narration", "visual", "camera", "description", "prompt"):
                if s.get(k):
                    print(f"{k}: {str(s[k])[:500]}")
else:
    print(json.dumps(out, ensure_ascii=False, indent=2)[:15000])
