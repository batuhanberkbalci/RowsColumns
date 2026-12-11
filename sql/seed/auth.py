"""Seed: organizations, membership_tiers, users — owner: Beytullah Kaan Baba.

Milestone 2 targets (Section 7): 3 organizations, 10 tiers, ~100 users. Per organization:
1 admin, 3 lab managers, 28 approved members (one of them deactivated), 3 pending registrations
and 1 rejected one. The demo e-mails admin@ / manager1@ / member1@<domain> are documented in the
README; every account uses the password demo1234 (Werkzeug salted hash, NFR-01).
"""
from datetime import timedelta

from werkzeug.security import generate_password_hash

from sql.seed.common import DEMO_PASSWORD, slug

ORGANIZATIONS = [
    # name, type, contact e-mail, e-mail domain for seeded accounts
    ("ITU Prototyping Lab", "university", "protolab@itu.edu.tr", "protolab.demo"),
    ("Kadıköy Makers", "maker_space", "hello@kadikoymakers.org", "makers.demo"),
    ("Galata Creative Studio", "studio", "studio@galatacreative.com", "studio.demo"),
]

TIERS = [
    # name, max_active, max_hours_week, max_advance_days, description, is_default
    ("Student", 3, 10, 14, "Default tier for newly approved members.", True),
    ("Researcher", 5, 20, 30, "Graduate students and researchers.", False),
    ("Staff", 8, 40, 60, "Staff and long-term members.", False),
]

# Extra tier only in the first organization (10 tiers in total).
EXTRA_TIERS = {0: [("Industry Partner", 4, 15, 21, "External partners with a short-term agreement.", False)]}

MEMBERS_PER_ORG = 28
LAB_MANAGERS_PER_ORG = 3
PENDING_PER_ORG = 3


def _name(ctx):
    return f"{ctx.fake.first_name()} {ctx.fake.last_name()}"


def seed(cur, ctx):
    password_hash = generate_password_hash(DEMO_PASSWORD)  # one hash reused to keep seeding fast
    registered_at = ctx.now - timedelta(days=90)  # before every seeded reservation
    counts = {"organizations": 0, "membership_tiers": 0, "users": 0}
    used_emails = set()

    def add_user(org_id, domain, full_name, role, status, tier_id, student_no=None, local=None, active=True):
        local = local or slug(full_name)
        email = f"{local}@{domain}"
        n = 2
        while email in used_emails:
            email = f"{local}{n}@{domain}"
            n += 1
        used_emails.add(email)
        cur.execute(
            """
            INSERT INTO users (organization_id, tier_id, full_name, email, password_hash, role,
                               student_no, status, is_active, created_at, approved_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                org_id, tier_id, full_name, email, password_hash, role, student_no, status, active,
                registered_at,
                registered_at + timedelta(days=1) if status == "approved" else None,
            ),
        )
        counts["users"] += 1

    for org_index, (org_name, org_type, contact, domain) in enumerate(ORGANIZATIONS):
        cur.execute(
            "INSERT INTO organizations (name, type, contact_email) VALUES (%s, %s, %s) RETURNING organization_id",
            (org_name, org_type, contact),
        )
        org_id = cur.fetchone()["organization_id"]
        counts["organizations"] += 1

        tier_ids = {}
        for name, active, hours, advance, desc, is_default in TIERS + EXTRA_TIERS.get(org_index, []):
            cur.execute(
                """
                INSERT INTO membership_tiers (organization_id, name, max_active_reservations,
                       max_hours_per_week, max_advance_days, description, is_default)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING tier_id
                """,
                (org_id, name, active, hours, advance, desc, is_default),
            )
            tier_ids[name] = cur.fetchone()["tier_id"]
            counts["membership_tiers"] += 1

        add_user(org_id, domain, _name(ctx), "org_admin", "approved", tier_ids["Staff"], local="admin")
        for i in range(1, LAB_MANAGERS_PER_ORG + 1):
            add_user(org_id, domain, _name(ctx), "lab_manager", "approved", tier_ids["Staff"], local=f"manager{i}")
        for i in range(MEMBERS_PER_ORG):
            tier = "Researcher" if i % 4 == 3 else "Staff" if i % 9 == 8 else "Student"
            if org_index == 0 and i % 13 == 12:
                tier = "Industry Partner"
            add_user(org_id, domain, _name(ctx), "member", "approved", tier_ids[tier],
                     student_no=f"{1502 + org_id}{i:05d}", local=f"member{i + 1}",
                     active=(i != MEMBERS_PER_ORG - 1))  # the last member is deactivated (BR-7, BR-9)
        for i in range(1, PENDING_PER_ORG + 1):
            add_user(org_id, domain, _name(ctx), "member", "pending", None,
                     student_no=f"{1502 + org_id}9000{i}", local=f"pending{i}")
        add_user(org_id, domain, _name(ctx), "member", "rejected", None, student_no=f"{1502 + org_id}90009",
                 local="rejected1")
    return counts
