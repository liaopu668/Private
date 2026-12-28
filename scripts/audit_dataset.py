"""Run integrity, coverage and canonical fixture identity audits."""
import argparse, csv, json
from pathlib import Path
from football_agi.data_quality import audit_match_rows, audit_odds_rows, summarize_match_coverage
from football_agi.match_identity import audit_match_identities
from football_agi.team_names import TeamNameResolver

def read_csv(path):
    with open(path,newline="",encoding="utf-8-sig") as f: return list(csv.DictReader(f))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--matches",help="normalized matches CSV")
    parser.add_argument("--odds",help="normalized odds CSV")
    parser.add_argument("--aliases",help="optional team_aliases.json")
    parser.add_argument("--catalog",help="optional catalog with explicit expected match totals")
    args=parser.parse_args()
    report,failed={},False
    resolver=TeamNameResolver.from_json(args.aliases) if args.aliases else None
    catalog=json.loads(Path(args.catalog).read_text(encoding="utf-8")) if args.catalog else None
    if args.matches:
        rows=read_csv(args.matches)
        report["matches"]=audit_match_rows(rows)
        report["coverage"]=summarize_match_coverage(rows,catalog)
        report["fixture_identity"]=audit_match_identities(rows,resolver)
        failed=failed or not report["matches"]["passed"] or not report["fixture_identity"]["passed"]
        if resolver:
            names=sorted({n.strip() for r in rows for n in (r.get("home_team",""),r.get("away_team","")) if n and n.strip()})
            report["team_identity"]=resolver.audit_names(names)
    if args.odds:
        report["odds"]=audit_odds_rows(read_csv(args.odds))
        failed=failed or not report["odds"]["passed"]
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if failed: raise SystemExit(1)

if __name__=="__main__": main()
