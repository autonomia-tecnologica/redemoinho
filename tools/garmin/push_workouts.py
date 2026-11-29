#!/usr/bin/env python3
"""Build strength workouts from workouts/*.json and push them to Garmin Connect.

Usage: push_workouts.py [--dry-run] [files...]   (default: every workouts/*.json)
Between blocks and between superset items the rest is 'press to continue' (lap button),
only the rest after the last item of a set is timed. A workout with the same name is replaced in place (keeps its id); otherwise it is created.
Weights in the JSON are the TOTAL kg shown on the Garmin step.
"""
import argparse, json, sys
from pathlib import Path
from garminconnect.workout import (StrengthWorkout, WorkoutSegment, create_repeat_group,
    create_strength_exercise_step, create_strength_timed_step, create_strength_rest_step)
import garmin_client

HERE = Path(__file__).parent


LAP_BUTTON = {"conditionTypeId": 1, "conditionTypeKey": "lap.button", "displayOrder": 1, "displayable": True}


def button_rest(order):
    """Rest that ends when the person presses the lap button (moving to the next machine)."""
    r = create_strength_rest_step(0, order)
    r.endCondition = dict(LAP_BUTTON)
    r.endConditionValue = 0.0
    return r


def build(spec):
    order, groups = 1, []
    blocks = spec["blocks"]
    for bi, b in enumerate(blocks):
        g_order, order = order, order + 1
        steps = []
        for ii, it in enumerate(b["items"]):
            kw = dict(exercise_name=it["name"], weight_kg=it.get("kg"))
            if "seconds" in it:
                steps.append(create_strength_timed_step(it["category"], order, it["seconds"], **kw))
            else:
                steps.append(create_strength_exercise_step(it["category"], order, it["reps"], **kw))
            order += 1
            last = ii == len(b["items"]) - 1
            steps.append(create_strength_rest_step(b["rest"], order) if last else button_rest(order)); order += 1
        groups.append(create_repeat_group(b["sets"], steps, g_order))
        if bi < len(blocks) - 1:
            groups.append(button_rest(order)); order += 1
    w = StrengthWorkout(workoutName=spec["name"], description=spec.get("description"),
        estimatedDurationInSecs=0,
        workoutSegments=[WorkoutSegment(segmentOrder=1,
            sportType={"sportTypeId": 5, "sportTypeKey": "strength_training"}, workoutSteps=groups)])
    d = w.to_dict()
    # The library writes grams (kg*1000); Connect's own saved workouts keep plain kg
    # with the kilogram unit, so store the same way.
    def fix(steps):
        for s in steps:
            if s.get("workoutSteps"): fix(s["workoutSteps"])
            elif s.get("weightValue") is not None: s["weightValue"] = s["weightValue"] / 1000.0
    for seg in d["workoutSegments"]: fix(seg["workoutSteps"])
    return d


def show(d):
    def walk(steps, ind=0):
        for s in steps:
            if s.get("workoutSteps"):
                print(" " * ind + f"x{int(s['numberOfIterations'])}"); walk(s["workoutSteps"], ind + 2)
            elif s["stepType"]["stepTypeKey"] == "rest":
                btn = s["endCondition"]["conditionTypeKey"] == "lap.button"
                print(" " * ind + ("descanso: botão (troca de máquina)" if btn else f"descanso {int(s['endConditionValue'])}s"))
            else:
                u = "s" if s["endCondition"]["conditionTypeKey"] == "time" else " reps"
                kg = f" @ {s['weightValue']:g} kg" if s.get("weightValue") else ""
                print(" " * ind + f"{s['category']}/{s['exerciseName']} {int(s['endConditionValue'])}{u}{kg}")
    print("==", d["workoutName"])
    for seg in d["workoutSegments"]: walk(seg["workoutSteps"])


def main():
    p = argparse.ArgumentParser(); p.add_argument("--dry-run", action="store_true")
    p.add_argument("files", nargs="*"); a = p.parse_args()
    files = [Path(f) for f in a.files] or sorted((HERE / "workouts").glob("*.json"))
    g = None if a.dry_run else garmin_client.login()
    for f in files:
        d = build(json.loads(f.read_text())); show(d)
        if a.dry_run: continue
        ex = {w["workoutName"]: w["workoutId"] for w in g.get_workouts(0, 200)}
        if d["workoutName"] in ex:
            g.update_workout(ex[d["workoutName"]], d); print("atualizado:", ex[d["workoutName"]])
        else:
            print("criado:", g.upload_workout(d).get("workoutId"))

if __name__ == "__main__":
    main()
