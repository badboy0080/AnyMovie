from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from loop.agents.coordinator import CoordinatorAgent  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="AnyMovie Loop CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="运行预置 graph")
    run_p.add_argument("graph_id", choices=[
        "video_to_storyboard",
        "storyboard_to_assets",
        "assets_to_clips",
        "full_production",
    ])
    run_p.add_argument("--project-id", required=True)

    cap_p = sub.add_parser("capability", help="运行单个 capability")
    cap_p.add_argument("capability_id")
    cap_p.add_argument("--project-id", required=True)

    list_p = sub.add_parser("list", help="列出 capabilities")
    list_p.add_argument("what", choices=["capabilities"], nargs="?", default="capabilities")

    ingest_p = sub.add_parser("ingest-knowledge", help="重建导演知识库索引")
    ingest_p.add_argument("--rebuild", action="store_true", help="强制重建索引")

    args = parser.parse_args()
    coord = CoordinatorAgent()

    if args.command == "list":
        for cid in coord.list_capabilities():
            print(cid)
        return

    if args.command == "ingest-knowledge":
        from loop.knowledge.ingest import ingest_all

        store = ingest_all(rebuild=True)
        print(f"director_kb indexed: {len(store.chunks)} chunks -> output/director_kb/index.json")
        return

    if args.command == "capability":
        result = coord.run_capability(args.project_id, args.capability_id)
        print(result)
        return

    if args.command == "run":
        result = coord.run_graph(args.graph_id, args.project_id)
        print(result)


if __name__ == "__main__":
    main()
