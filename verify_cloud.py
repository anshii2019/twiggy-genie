"""Check all three services without logging credentials or creating a user."""

import os
import sys
import httpx
import agent
import commerce as c


def check():
    if not (
        c.private_db
        and os.getenv("SUPABASE_PUBLISHABLE_KEY")
        and os.getenv("GROQ_API_KEY")
    ):
        sys.exit("Missing cloud settings. Run configure.py first.")
    try:
        with c.db.connect() as conn:
            assert conn.exec_driver_sql("SELECT 1").scalar() == 1
        print("PostgreSQL connection OK")
        auth = httpx.get(
            os.environ["SUPABASE_URL"].rstrip("/") + "/auth/v1/settings",
            headers={"apikey": os.environ["SUPABASE_PUBLISHABLE_KEY"]},
            timeout=10,
        )
        auth.raise_for_status()
        if not auth.json().get("external", {}).get("email"):
            sys.exit("Enable email sign-in in Supabase Auth.")
        print("Supabase Auth settings OK")
        plan, usage = agent.groq("Get me a spicy dosa under 300", [])
        if usage.get("fallback") or not usage.get("total_tokens"):
            sys.exit("Groq did not return a usable plan. Check key, model and quota.")
        print("Groq tool call OK")
    except Exception as e:
        sys.exit(
            "Connection check failed: "
            + type(e).__name__
            + " (details withheld to protect credentials)."
        )


if __name__ == "__main__":
    check()
