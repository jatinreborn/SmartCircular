"""Offline evaluation. Run with python -m scripts.evaluate_extraction [--baseline]."""
import argparse
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .extraction_cases import DEV, EVAL, PROFILES

BASELINE = "a2323989a3bf29823af51fa09178e227e2355fd6"


def score(cases, extract, matching, models):
    people = {label: models.StudentProfile(branch=b, semester=s, cgpa=c)
              for label, b, s, c in PROFILES}
    counts = {k: Counter() for k in ("dates", "recipients", "documents", "actions")}
    correct = Counter()
    classified = aligned = elapsed = 0
    for c in cases:
        start = perf_counter()
        r = extract(c.text)
        if hasattr(matching, "candidate_eligibility"):
            eligibility = matching.candidate_eligibility(r)
        else:
            eligibility = models.CircularEligibility(branches_csv=",".join(r.branches),
                semesters_csv=",".join(map(str, r.semesters)), minimum_cgpa=r.minimum_cgpa,
                exclusions="\n".join(r.exclusions))
        results = matching.suggest_recipients(eligibility, list(people.values()))
        elapsed += perf_counter() - start
        expected = [tuple(pair.split(":")) for pair in c.dates.split()]
        actual = [(d.value.isoformat(), d.kind) for d in r.dates if d.value]
        paired = sum((Counter(x[0] for x in expected) & Counter(x[0] for x in actual)).values())
        kinds = sum((Counter(expected) & Counter(actual)).values())
        classified += kinds
        aligned += paired
        errors = []
        if kinds != paired:
            errors.append("classification")
        for field, gold, predicted in [
            ("dates", [x[0] for x in expected], [x[0] for x in actual]),
            ("recipients", list(c.recipients), [k for k, m in zip(people, results) if m.eligible]),
            ("documents", c.documents.split("|") if c.documents else [], [x for x, _ in r.documents]),
            ("actions", c.actions.split("|") if c.actions else [], [x for x, _ in r.actions]),
        ]:
            left, right = Counter(gold), Counter(predicted)
            counts[field].update(tp=sum((left & right).values()), gold=len(gold), predicted=len(predicted))
            if left != right:
                errors.append(field)
        bounds = []
        for side, operator in (("minimum", ">"), ("maximum", "<")):
            value = getattr(r, side + "_cgpa", None)
            if value is not None:
                inclusive = "" if getattr(r, side + "_exclusive", False) else "="
                bounds.append(f"{operator}{inclusive}{value:g}")
        for field, match in [
            ("branches", set(c.branches.split()) == set(r.branches)),
            ("semesters", sorted(map(int, c.semesters)) == sorted(r.semesters)),
            ("cgpa", c.cgpa == " ".join(bounds)),
        ]:
            correct[field] += match
            if not match:
                errors.append(field)
        if hasattr(r, "eligibility_state") and r.eligibility_state != c.state:
            errors.append("eligibility state")
        if errors:
            print(" ", c.name, ":", ", ".join(errors))
    for name, metric in counts.items():
        t, p, g = (metric[k] for k in ("tp", "predicted", "gold"))
        print(f"{name}: TP={t}, predicted={p}, gold={g}, P={t/(p or 1):.2%}, R={t/(g or 1):.2%}, F1={2*t/(p+g or 1):.2%}")
    print(f"classification {classified}/{aligned} ({classified/(aligned or 1):.2%})")
    print(" ".join(f"{k} {v}/{len(cases)} ({v/len(cases):.2%})" for k, v in correct.items()))
    print(f"Time {elapsed*1000:.2f} ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        if args.baseline:
            # Read only tracked Python source. Never switch branches or load local data files.
            paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASELINE, "app", "config.py"])
            for name in paths.decode().splitlines():
                if name.endswith(".py"):
                    dest = Path(temp) / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(subprocess.check_output(["git", "show", f"{BASELINE}:{name}"]))
            sys.path.insert(0, temp)
        from app import models
        from app.services import matching
        from app.services.information_extractor import extract_candidates

        print("Synthetic evaluation", BASELINE if args.baseline else "working tree")
        for split, cases in [("Development", DEV), ("Evaluation", EVAL), ("Combined", DEV + EVAL)]:
            print(split, len(cases))
            score(cases, extract_candidates, matching, models)


if __name__ == "__main__":
    main()
