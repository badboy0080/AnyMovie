# -*- coding: utf-8 -*-
import json
import sys

sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import get_thread

thread_id = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
run_id = "skill_9eb05ce8-7c2d-4a2d-8e98-72d168f13d04"
run = get_thread(thread_id, run_id=run_id, after_seq=0)

questionnaires = []
for entry in run.get("entry_list") or []:
    msg = entry.get("message") or {}
    for block in msg.get("content") or []:
        if block.get("sub_type") == "biz/x_data_dynamic_questionnaire":
            questionnaires.append(block)

with open(r"g:\AICoding\网页设计Test\xyq_questionnaire.json", "w", encoding="utf-8") as f:
    json.dump(questionnaires, f, ensure_ascii=False, indent=2)
print(json.dumps(questionnaires, ensure_ascii=False, indent=2))
