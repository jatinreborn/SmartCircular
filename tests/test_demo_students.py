from collections import Counter

from scripts.seed import BRANCHES, build_student_records


def test_demo_seed_builds_200_unique_students_across_five_branches():
    records = build_student_records()

    assert len(records) == 200
    assert {record["branch"] for record in records} == set(BRANCHES)
    assert Counter(record["branch"] for record in records) == {
        "CSE": 40, "AIDS": 40, "AIML": 40, "ECE": 40, "MECH": 40
    }
    assert len({record["usn"] for record in records}) == 200
    assert len({record["email"] for record in records}) == 200
    assert all(1 <= record["semester"] <= 8 for record in records)
    assert all(record["section"] in {"A", "B", "C", "D"} for record in records)
    assert all(6.0 <= record["cgpa"] <= 10.0 for record in records)
