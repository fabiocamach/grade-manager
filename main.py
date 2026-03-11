#!/usr/bin/env python3

import sqlite3
import csv
import os
import math
from datetime import date

import pandas as pd
from tabulate import tabulate


DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "grades.db")

# (cutoff, letter, gpa points)
GRADE_SCALE = [
    (93, "A", 4.0),
    (90, "A-", 3.7),
    (87, "B+", 3.3),
    (83, "B", 3.0),
    (80, "B-", 2.7),
    (77, "C+", 2.3),
    (73, "C", 2.0),
    (70, "C-", 1.7),
    (67, "D+", 1.3),
    (65, "D", 1.0),
    (0, "F", 0.0),
]


def score_to_letter(score):
    for cutoff, letter, _ in GRADE_SCALE:
        if score >= cutoff:
            return letter
    return "F"


def score_to_gpa(score):
    for cutoff, _, gpa in GRADE_SCALE:
        if score >= cutoff:
            return gpa
    return 0.0


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = connect()
    # just run this on startup, creates tables if they don't exist
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS subjects (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS grades (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id   INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            subject_id   INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            score        REAL NOT NULL CHECK(score >= 0 AND score <= 100),
            letter_grade TEXT NOT NULL,
            UNIQUE(student_id, subject_id)
        );
        CREATE TABLE IF NOT EXISTS attendance (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            date       TEXT NOT NULL,
            status     TEXT NOT NULL CHECK(status IN ('P','A','E')),
            UNIQUE(student_id, date)
        );
    """)
    conn.commit()
    conn.close()


# quick helper so I don't have to repeat try/except everywhere
def get_int(prompt, lo=None, hi=None):
    while True:
        try:
            val = int(input(prompt))
            if (lo is None or val >= lo) and (hi is None or val <= hi):
                return val
        except ValueError:
            pass
        print("  Enter a valid number.", end="")
        if lo is not None and hi is not None:
            print(f" ({lo}-{hi})", end="")
        print()


def get_float(prompt, lo=None, hi=None):
    while True:
        try:
            val = float(input(prompt))
            if (lo is None or val >= lo) and (hi is None or val <= hi):
                return val
        except ValueError:
            pass
        print("  Invalid input.")


def manage_students():
    conn = connect()
    while True:
        print("\n--- Students ---")
        print("1) List  2) Add  3) Remove  0) Back")
        choice = get_int("> ", 0, 3)

        if choice == 0:
            break

        elif choice == 1:
            rows = conn.execute("SELECT id, name FROM students ORDER BY name").fetchall()
            if rows:
                print(tabulate(rows, headers=["ID", "Name"], tablefmt="simple"))
            else:
                print("No students yet.")

        elif choice == 2:
            name = input("Name: ").strip()
            if not name:
                print("Can't be empty.")
                continue
            conn.execute("INSERT INTO students (name) VALUES (?)", (name,))
            conn.commit()
            print(f"Added {name}.")

        elif choice == 3:
            rows = conn.execute("SELECT id, name FROM students ORDER BY name").fetchall()
            if not rows:
                print("Nothing to remove.")
                continue
            print(tabulate(rows, headers=["ID", "Name"], tablefmt="simple"))
            sid = get_int("ID to remove: ")
            match = conn.execute("SELECT name FROM students WHERE id=?", (sid,)).fetchone()
            if not match:
                print("Bad ID.")
                continue
            if input(f"Remove {match[0]}? This deletes all their data. (y/n): ").lower() == "y":
                conn.execute("DELETE FROM students WHERE id=?", (sid,))
                conn.commit()
                print("Done.")

    conn.close()


def manage_subjects():
    conn = connect()
    while True:
        print("\n--- Subjects ---")
        print("1) List  2) Add  3) Remove  0) Back")
        choice = get_int("> ", 0, 3)

        if choice == 0:
            break

        elif choice == 1:
            rows = conn.execute("SELECT id, name FROM subjects ORDER BY name").fetchall()
            print(tabulate(rows, headers=["ID", "Name"], tablefmt="simple") if rows else "No subjects yet.")

        elif choice == 2:
            name = input("Subject name: ").strip()
            if not name:
                print("Can't be empty.")
                continue
            try:
                conn.execute("INSERT INTO subjects (name) VALUES (?)", (name,))
                conn.commit()
                print(f"Added {name}.")
            except sqlite3.IntegrityError:
                print("Already exists.")

        elif choice == 3:
            rows = conn.execute("SELECT id, name FROM subjects ORDER BY name").fetchall()
            if not rows:
                print("Nothing to remove.")
                continue
            print(tabulate(rows, headers=["ID", "Name"], tablefmt="simple"))
            sid = get_int("ID: ")
            match = conn.execute("SELECT name FROM subjects WHERE id=?", (sid,)).fetchone()
            if not match:
                print("Bad ID.")
                continue
            if input(f"Remove {match[0]} + all its grades? (y/n): ").lower() == "y":
                conn.execute("DELETE FROM subjects WHERE id=?", (sid,))
                conn.commit()
                print("Removed.")

    conn.close()


def pick_student(conn):
    rows = conn.execute("SELECT id, name FROM students ORDER BY name").fetchall()
    if not rows:
        print("No students found.")
        return None
    print(tabulate(rows, headers=["ID", "Name"], tablefmt="simple"))
    sid = get_int("Student ID: ")
    return conn.execute("SELECT id, name FROM students WHERE id=?", (sid,)).fetchone()


def pick_subject(conn):
    rows = conn.execute("SELECT id, name FROM subjects ORDER BY name").fetchall()
    if not rows:
        print("No subjects found.")
        return None
    print(tabulate(rows, headers=["ID", "Name"], tablefmt="simple"))
    sid = get_int("Subject ID: ")
    return conn.execute("SELECT id, name FROM subjects WHERE id=?", (sid,)).fetchone()


def manage_grades():
    conn = connect()
    while True:
        print("\n--- Grades ---")
        print("1) By student  2) By subject  3) Enter/update  0) Back")
        choice = get_int("> ", 0, 3)

        if choice == 0:
            break

        elif choice == 1:
            s = pick_student(conn)
            if not s:
                continue
            sid, sname = s
            rows = conn.execute(
                "SELECT sub.name, g.score, g.letter_grade FROM grades g "
                "JOIN subjects sub ON sub.id = g.subject_id "
                "WHERE g.student_id=? ORDER BY sub.name", (sid,)
            ).fetchall()
            if not rows:
                print(f"No grades for {sname}.")
                continue
            table = [(subj, f"{score:.1f}", letter) for subj, score, letter in rows]
            print(tabulate(table, headers=["Subject", "Score", "Grade"], tablefmt="simple"))
            gpa = sum(score_to_gpa(r[1]) for r in rows) / len(rows)
            print(f"GPA: {gpa:.2f}")

        elif choice == 2:
            sub = pick_subject(conn)
            if not sub:
                continue
            subid, subname = sub
            rows = conn.execute(
                "SELECT st.name, g.score, g.letter_grade FROM grades g "
                "JOIN students st ON st.id = g.student_id "
                "WHERE g.subject_id=? ORDER BY st.name", (subid,)
            ).fetchall()
            if rows:
                print(tabulate(
                    [(n, f"{s:.1f}", l) for n, s, l in rows],
                    headers=["Student", "Score", "Grade"], tablefmt="simple"
                ))
            else:
                print("No grades yet.")

        elif choice == 3:
            s = pick_student(conn)
            if not s:
                continue
            sub = pick_subject(conn)
            if not sub:
                continue
            sid, sname = s
            subid, subname = sub
            score = get_float(f"Score for {sname} in {subname} (0-100): ", 0, 100)
            letter = score_to_letter(score)
            conn.execute(
                "INSERT INTO grades (student_id, subject_id, score, letter_grade) VALUES (?,?,?,?) "
                "ON CONFLICT(student_id, subject_id) DO UPDATE SET score=excluded.score, letter_grade=excluded.letter_grade",
                (sid, subid, score, letter)
            )
            conn.commit()
            print(f"{sname}: {score:.1f} ({letter}) in {subname}")

    conn.close()


def manage_attendance():
    conn = connect()
    while True:
        print("\n--- Attendance ---")
        print("1) Record by date  2) View by student  3) View by date  0) Back")
        choice = get_int("> ", 0, 3)

        if choice == 0:
            break

        elif choice == 1:
            today = date.today().isoformat()
            date_str = input(f"Date [{today}]: ").strip() or today
            students = conn.execute("SELECT id, name FROM students ORDER BY name").fetchall()
            if not students:
                print("No students.")
                continue
            print("P=Present  A=Absent  E=Excused")
            entries = []
            for sid, name in students:
                while True:
                    status = input(f"  {name}: ").strip().upper() or "P"
                    if status in ("P", "A", "E"):
                        entries.append((sid, date_str, status))
                        break
                    print("  P, A, or E only.")
            conn.executemany(
                "INSERT INTO attendance (student_id, date, status) VALUES (?,?,?) "
                "ON CONFLICT(student_id, date) DO UPDATE SET status=excluded.status",
                entries
            )
            conn.commit()
            print(f"Saved {len(entries)} records.")

        elif choice == 2:
            s = pick_student(conn)
            if not s:
                continue
            sid, sname = s
            rows = conn.execute(
                "SELECT date, status FROM attendance WHERE student_id=? ORDER BY date", (sid,)
            ).fetchall()
            if not rows:
                print("No records.")
                continue
            print(tabulate(rows, headers=["Date", "Status"], tablefmt="simple"))
            present = sum(1 for _, st in rows if st in ("P", "E"))
            print(f"Rate: {present}/{len(rows)} ({present/len(rows)*100:.1f}%)")

        elif choice == 3:
            date_str = input("Date (YYYY-MM-DD): ").strip()
            rows = conn.execute(
                "SELECT st.name, a.status FROM attendance a "
                "JOIN students st ON st.id=a.student_id "
                "WHERE a.date=? ORDER BY st.name", (date_str,)
            ).fetchall()
            if rows:
                print(tabulate(rows, headers=["Student", "Status"], tablefmt="simple"))
            else:
                print("No records for that date.")

    conn.close()


def student_report():
    conn = connect()
    s = pick_student(conn)
    if not s:
        conn.close()
        return
    sid, sname = s

    grades = conn.execute(
        "SELECT sub.name, g.score, g.letter_grade FROM grades g "
        "JOIN subjects sub ON sub.id=g.subject_id "
        "WHERE g.student_id=? ORDER BY sub.name", (sid,)
    ).fetchall()

    print(f"\n{'='*36}")
    print(f"  {sname}")
    print(f"{'='*36}")

    if grades:
        print(tabulate(
            [(subj, f"{sc:.1f}", lt, f"{score_to_gpa(sc):.1f}") for subj, sc, lt in grades],
            headers=["Subject", "Score", "Grade", "GPA pts"], tablefmt="simple"
        ))
        scores = [r[1] for r in grades]
        gpa = sum(score_to_gpa(s) for s in scores) / len(scores)
        print(f"\nGPA: {gpa:.2f}  |  High: {max(scores):.1f}  Low: {min(scores):.1f}")
    else:
        print("No grades.")

    att = conn.execute(
        "SELECT date, status FROM attendance WHERE student_id=? ORDER BY date", (sid,)
    ).fetchall()
    if att:
        present = sum(1 for _, st in att if st in ("P", "E"))
        absent = sum(1 for _, st in att if st == "A")
        excused = sum(1 for _, st in att if st == "E")
        print(f"Attendance: {present}/{len(att)} ({present/len(att)*100:.1f}%)")
        print(f"  Present: {present-excused}  Excused: {excused}  Absent: {absent}")
    else:
        print("No attendance records.")

    conn.close()


def class_statistics():
    conn = connect()
    subjects = conn.execute("SELECT id, name FROM subjects ORDER BY name").fetchall()
    if not subjects:
        print("No subjects.")
        conn.close()
        return

    for subid, subname in subjects:
        rows = conn.execute("SELECT score FROM grades WHERE subject_id=?", (subid,)).fetchall()
        if not rows:
            print(f"\n{subname}: no data")
            continue
        df = pd.DataFrame(rows, columns=["score"])
        print(f"\n{subname} ({len(df)} students)")
        print(f"  avg={df['score'].mean():.1f}  high={df['score'].max():.1f}  "
              f"low={df['score'].min():.1f}  std={df['score'].std(ddof=0):.1f}")

    conn.close()


def grading_curves():
    conn = connect()
    sub = pick_subject(conn)
    if not sub:
        conn.close()
        return
    subid, subname = sub

    rows = conn.execute(
        "SELECT g.id, st.name, g.score FROM grades g "
        "JOIN students st ON st.id=g.student_id "
        "WHERE g.subject_id=? ORDER BY st.name", (subid,)
    ).fetchall()
    if not rows:
        print("No grades to curve.")
        conn.close()
        return

    ids = [r[0] for r in rows]
    names = [r[1] for r in rows]
    old = [r[2] for r in rows]

    print(f"\nCurve options for {subname}:")
    print("1) Flat boost  2) Scale to 100  3) Bell curve  0) Cancel")
    choice = get_int("> ", 0, 3)

    if choice == 0:
        conn.close()
        return
    elif choice == 1:
        boost = get_float("Points to add: ", 0)
        new = [min(s + boost, 100.0) for s in old]
    elif choice == 2:
        top = max(old)
        if top == 0:
            print("All zeros, nothing to scale.")
            conn.close()
            return
        new = [min(s * 100.0 / top, 100.0) for s in old]
    elif choice == 3:
        target_mean = get_float("Target mean: ", 0, 100)
        target_std = get_float("Target std dev: ", 0.1, 50)
        mean = sum(old) / len(old)
        std = (sum((s - mean)**2 for s in old) / len(old)) ** 0.5
        if std == 0:
            print("All scores identical, can't normalize.")
            conn.close()
            return
        new = [max(0, min(100, target_mean + (s - mean) / std * target_std)) for s in old]

    print(tabulate(
        [(names[i], f"{old[i]:.1f}", f"{new[i]:.1f}", f"{new[i]-old[i]:+.1f}") for i in range(len(names))],
        headers=["Student", "Old", "New", "Δ"], tablefmt="simple"
    ))

    if input("Apply? (y/n): ").lower() == "y":
        for i, gid in enumerate(ids):
            conn.execute("UPDATE grades SET score=?, letter_grade=? WHERE id=?",
                         (round(new[i], 2), score_to_letter(new[i]), gid))
        conn.commit()
        print("Done.")
    else:
        print("Cancelled.")

    conn.close()


def export_csv():
    conn = connect()
    students = conn.execute("SELECT id, name FROM students ORDER BY name").fetchall()
    subjects = conn.execute("SELECT id, name FROM subjects ORDER BY name").fetchall()

    if not students:
        print("No students.")
        conn.close()
        return

    filepath = "class_report.csv"
    with open(filepath, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Student"] + [s[1] for s in subjects] + ["GPA", "Attendance %"])

        for sid, sname in students:
            row = [sname]
            gpa_scores = []

            for subid, _ in subjects:
                g = conn.execute(
                    "SELECT score, letter_grade FROM grades WHERE student_id=? AND subject_id=?",
                    (sid, subid)
                ).fetchone()
                if g:
                    row.append(f"{g[0]:.1f} ({g[1]})")
                    gpa_scores.append(g[0])
                else:
                    row.append("-")

            row.append(f"{sum(score_to_gpa(s) for s in gpa_scores)/len(gpa_scores):.2f}" if gpa_scores else "-")

            att = conn.execute(
                "SELECT COUNT(*), SUM(CASE WHEN status IN ('P','E') THEN 1 ELSE 0 END) "
                "FROM attendance WHERE student_id=?", (sid,)
            ).fetchone()
            total, present = att
            row.append(f"{present/total*100:.1f}%" if total else "-")

            writer.writerow(row)

    print(f"Saved to {filepath}")
    conn.close()


def main():
    init_db()
    print("Student Grade Manager")

    while True:
        print("\n1) Students  2) Subjects  3) Grades  4) Attendance")
        print("5) Report    6) Stats     7) Curves  8) Export CSV  0) Quit")
        choice = get_int("> ", 0, 8)

        if choice == 0:
            break
        elif choice == 1: manage_students()
        elif choice == 2: manage_subjects()
        elif choice == 3: manage_grades()
        elif choice == 4: manage_attendance()
        elif choice == 5: student_report()
        elif choice == 6: class_statistics()
        elif choice == 7: grading_curves()
        elif choice == 8: export_csv()


if __name__ == "__main__":
    main()
