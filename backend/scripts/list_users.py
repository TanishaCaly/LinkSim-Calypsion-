"""
Admin CLI: list the registered LinkSim accounts, for your own reference.

Shows each user's id, username, email, verified status, active status and
sign-up date. Passwords are stored only as a one-way hash and cannot be shown
(by design — see backend/api/auth.py). To get a locked-out user back in, send
them through the forgot-password flow rather than reading their password.

Usage:
    python -m backend.scripts.list_users                 # table of all users
    python -m backend.scripts.list_users --csv           # CSV (for a spreadsheet)
    python -m backend.scripts.list_users --search <text> # filter by username/email
"""
import sys

from backend.storage import SessionLocal
from backend.storage.models import User


def _fmt_date(d):
    return d.strftime("%Y-%m-%d %H:%M") if d else ""


def main():
    args = sys.argv[1:]
    as_csv = "--csv" in args
    search = None
    if "--search" in args:
        i = args.index("--search")
        if i + 1 < len(args):
            search = args[i + 1].strip().lower()

    db = SessionLocal()
    try:
        q = db.query(User).order_by(User.id)
        if search:
            like = f"%{search}%"
            q = q.filter((User.username.ilike(like)) | (User.email.ilike(like)))
        users = q.all()

        if not users:
            print("No users found." if not search else f"No users match {search!r}.")
            return

        rows = [
            (str(u.id), u.username or "", u.email or "",
             "yes" if u.email_verified else "no",
             "yes" if u.is_active else "no",
             _fmt_date(u.created_at))
            for u in users
        ]
        headers = ("ID", "Username", "Email", "Verified", "Active", "Signed up")

        if as_csv:
            import csv
            w = csv.writer(sys.stdout)
            w.writerow(headers)
            w.writerows(rows)
        else:
            widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
            line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
            print(line)
            print("  ".join("-" * widths[i] for i in range(len(headers))))
            for r in rows:
                print("  ".join(r[i].ljust(widths[i]) for i in range(len(headers))))
            print(f"\n{len(users)} user(s). Passwords are hashed and cannot be shown; "
                  f"use the forgot-password flow to reset a locked-out account.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
