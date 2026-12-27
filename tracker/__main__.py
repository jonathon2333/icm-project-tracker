import argparse
import json
import sqlite3
from pathlib import Path
from . import core

def main():
    p = argparse.ArgumentParser(description="Local ICM tracker; private data only")
    s = p.add_subparsers(dest="cmd", required=True)
    for name in ("init","show","verify","desk"):
        a = s.add_parser(name)
        a.add_argument("database")
        if name in ("verify", "show", "desk"):
            a.add_argument("--expected-head")
            a.add_argument("--expected-revision",type=int)
        if name == "desk":
            a.add_argument("--as-of")
            a.add_argument("--stale-days",type=int,default=7)
    a = s.add_parser("apply")
    a.add_argument("database")
    a.add_argument("request", help="JSON request file with event_id, project_id, expected_rev, action and payload")
    for name in ("backup","restore"):
        a = s.add_parser(name)
        a.add_argument("database")
        a.add_argument("destination")
    args = p.parse_args()
    try:
        if args.cmd=="init":
            core.init(args.database); result=core.verify(args.database)
        elif args.cmd=="verify":
            result=core.verify(args.database,args.expected_head,args.expected_revision)
        elif args.cmd=="show":
            result=core.projects(args.database,args.expected_head,args.expected_revision)
        elif args.cmd=="desk":
            result=core.decision_desk(args.database,args.as_of,args.stale_days,args.expected_head,args.expected_revision)
        elif args.cmd=="apply":
            result=core.apply(args.database,**json.loads(Path(args.request).read_text()))
        elif args.cmd=="backup":
            result=core.backup(args.database,args.destination)
        else:
            result=core.restore(args.database,args.destination)
    except (ValueError, TypeError, OSError, sqlite3.Error, KeyError) as exc:
        p.exit(2,f"HOLD: {exc}\n")
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__ == "__main__":
    main()
