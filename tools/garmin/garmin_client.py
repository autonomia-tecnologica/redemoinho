#!/usr/bin/env python3
"""Garmin Connect client: login (secrets from sops), list activities, dump a strength activity.

Usage:
  garmin_client.py list [--type strength_training] [--limit 20]
  garmin_client.py show <activity_id>
  garmin_client.py backup-workouts [--out DIR]
Credentials: garmin_email / garmin_pass in dotfiles/secrets.enc.yaml (sops).
Session tokens are cached in ~/.cache/garmin/tokens (outside the repo).
"""
import argparse, json, os, subprocess, sys
from pathlib import Path
import yaml
from garminconnect import Garmin

CFG = json.loads((Path(__file__).with_name("config.json")).read_text())
SECRETS = os.path.expanduser(CFG["secrets_file"])
TOKENS = os.path.expanduser(CFG["token_dir"])


def secrets():
    out = subprocess.run(["sops", "-d", SECRETS], check=True, capture_output=True, text=True).stdout
    return yaml.safe_load(out)


def login():
    Path(TOKENS).mkdir(parents=True, exist_ok=True)
    try:
        g = Garmin()
        g.login(TOKENS)
        return g
    except Exception:
        s = secrets()
        g = Garmin(s["garmin_email"], s["garmin_pass"],
                   prompt_mfa=lambda: input("Garmin MFA code: "))
        g.login(TOKENS)
        return g


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list")
    l.add_argument("--type", default=CFG["default_activity_type"])
    l.add_argument("--limit", type=int, default=CFG["default_limit"])
    s = sub.add_parser("show")
    s.add_argument("activity_id")
    b = sub.add_parser("backup-workouts")
    b.add_argument("--out", default=CFG["workout_backup_dir"])
    a = p.parse_args()
    g = login()
    if a.cmd == "backup-workouts":
        out = Path(os.path.expanduser(a.out))
        out.mkdir(parents=True, exist_ok=True)
        for w in g.get_workouts(0, 200):
            full = g.get_workout_by_id(w["workoutId"])
            name = "".join(ch if ch not in '/\\:*?"<>|' else "-" for ch in w["workoutName"])
            f = out / f"{w['workoutId']} - {name}.json"
            f.write_text(json.dumps(full, ensure_ascii=False, indent=1))
            print("salvo:", f.name)
    elif a.cmd == "list":
        for x in g.get_activities(0, a.limit * 5):
            t = x.get("activityType", {}).get("typeKey")
            if a.type and t != a.type:
                continue
            print(x["activityId"], x["startTimeLocal"], round(x["duration"] / 60), "min", t, x.get("activityName"))
    else:
        print(json.dumps(g.get_activity_exercise_sets(a.activity_id), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
