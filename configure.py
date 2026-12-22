"""Local-only credential form. No network calls and no secrets on stdout."""

import os
import re
from pathlib import Path
from urllib.parse import quote, urlsplit


def settings(groq, url, key, db, password):
    url = url.rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", url):
        raise ValueError("Use your https://PROJECTREF.supabase.co project URL.")
    ref = urlsplit(url).hostname.split(".")[0]
    if not re.fullmatch(r"gsk_[\w-]+", groq):
        raise ValueError("Enter your Groq API key.")
    if not re.fullmatch(r"sb_publishable_[\w-]+", key):
        raise ValueError(
            "Use a Supabase publishable key, never a secret or service-role key."
        )
    db = db.strip().replace("[YOUR-DATABASE-PASSWORD]", "[YOUR-PASSWORD]")
    if not password or "[YOUR-PASSWORD]" not in db:
        raise ValueError(
            "Keep the password placeholder in the Session pooler URI and enter the password separately."
        )
    db = db.replace("[YOUR-PASSWORD]", quote(password, safe=""))
    u = urlsplit(db)
    if (
        u.scheme != "postgresql"
        or u.username != "postgres." + ref
        or not re.fullmatch(r"[a-z0-9-]+\.pooler\.supabase\.com", u.hostname or "")
        or u.port != 5432
        or u.path != "/postgres"
        or u.query not in ("", "sslmode=require")
        or u.fragment
    ):
        raise ValueError("Use the Session pooler URI for this project, port 5432.")
    return dict(
        GROQ_API_KEY=groq,
        SUPABASE_URL=url,
        SUPABASE_PUBLISHABLE_KEY=key,
        DATABASE_URL=db.split("?")[0] + "?sslmode=require",
    )


def form():
    import tkinter as tk
    from tkinter import ttk, messagebox

    root = tk.Tk()
    root.title("Twiggy Genie • Private cloud setup")
    frame = ttk.Frame(root, padding=24)
    frame.pack()
    ttk.Label(frame, text="Cloud credentials", font=("Segoe UI", 16, "bold")).pack(
        anchor="w"
    )
    ttk.Label(
        frame, text="Saved locally in .env.cloud. Your local database stays unchanged."
    ).pack(anchor="w")
    entries = []
    for i, label in enumerate(
        [
            "Groq API key",
            "Supabase project URL",
            "Supabase publishable key",
        "Session pooler URI (keep the password placeholder)",
            "Database password",
        ]
    ):
        ttk.Label(frame, text=label).pack(anchor="w", pady=(12, 2))
        e = ttk.Entry(frame, width=72, show="*" if i in (0, 2, 4) else "")
        e.pack()
        entries.append(e)
    preset = Path(__file__).with_name(".env.prefill")
    if preset.exists():
        for entry, value in zip(entries[1:3], preset.read_text(encoding="utf8").splitlines()):
            entry.insert(0, value)

    def save():
        try:
            data = settings(*[x.get().strip() for x in entries[:4]], entries[4].get())
            path = Path(__file__).with_name(".env.cloud")
            if path.exists() and not messagebox.askyesno(
                "Replace cloud settings?", "Replace existing .env.cloud?"
            ):
                return
            tmp = path.with_suffix(".cloud.tmp")
            tmp.write_text(
                "".join(f"{k}={v}\n" for k, v in data.items()), encoding="utf8"
            )
            os.replace(tmp, path)
        except ValueError as e:
            messagebox.showerror("Check your settings", str(e))
            return
        messagebox.showinfo(
            "Saved", "Local settings saved. Return to chat for connection checks."
        )
        root.destroy()

    ttk.Button(frame, text="Save locally", command=save).pack(pady=(18, 0))
    root.mainloop()


if __name__ == "__main__":
    form()
