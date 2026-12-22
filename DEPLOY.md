# Twiggy Genie cloud checklist

The existing service uses direct Render configuration on the free plan. Manage its variables in Render, including GROQ_MODEL=openai/gpt-oss-20b, TWIGGY_CLOUD=1 and GROQ_REQUESTS_PER_MINUTE=8. The Blueprint below is an alternative for a fresh deployment. Do not create a second service for the existing app.

## 1. Prepare credentials

Use a dedicated Supabase project. From Connect select the Session pooler URI on port 5432. Keep the [YOUR-PASSWORD] placeholder. Use the project URL and publishable key from the project settings. Enable email authentication. From the Groq Console create a project API key and configure spending and usage limits.

On this Windows workspace double-click **Cloud setup.cmd**. Enter the four values above plus your database password. The form encodes the password and writes a plaintext .env.cloud file locally. Keep it private. Git, the Docker build context and the source archive exclude it. No Supabase service-role key, GitHub password or Render API key is required.

Run these commands from the project folder after saving.

```powershell
.venv/Scripts/python verify_cloud.py
.venv/Scripts/python -m uvicorn main:app --port 8010 --no-access-log
```

The first command makes a database query, checks Auth settings and makes one small Groq request that can count toward your bill. The second starts a separate app instance and creates the twiggy_private schema and tables. Leave this schema outside the Supabase Data API exposed schemas. It loads the restaurant and dish data only. Existing local accounts and orders stay local. To return to local mode move .env.cloud outside the repository to a private location and restart.

## 2. Publish the source and service

Use a new public GitHub repository named twiggy-genie for the assignment. Only publish after reviewing the tracked files and confirming you may redistribute the supplied dataset. Never publish the complete working folder. Do not include the personal assignment PDF, .env files, local database, logs or virtual environment.

In Render select New → Blueprint, connect the repository and choose render.yaml at its root. The Blueprint builds the frontend and backend together. Enter GROQ_API_KEY, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and DATABASE_URL from .env.cloud directly in the Render secret fields. Use the generated encoded database URL. Future secret updates must be made in Render. No separate Vercel deployment is needed.

Set the Supabase Auth Site URL to the resulting HTTPS URL. Verify a fresh test account by email and sign in. The app uses Render's hostname automatically for MCP. Set PUBLIC_HOST if adding a custom domain. The free service sleeps after inactivity. Allow time for cold starts or select a paid always-on instance if needed. No paid service is provisioned by this repository.

## 3. Verify before submitting

- Check /api/health for 120 restaurants, 3000 dishes, Groq, Supabase and postgresql. Labels report configuration, not proof of an API call.
- Run `.venv/Scripts/python check_mcp.py https://YOUR-HOST` against the public service. This creates a test account and a simulated order, then cancels it.
- Test signup, login, order, voice controls, and a second-browser group link in an incognito window. External assistants need /mcp with a bearer token generated using POST /api/eval/token.
- Configure INPUT_PER_M and OUTPUT_PER_M with current model pricing, then run `.venv/Scripts/python evaluate.py` to refresh the 40-case report with Groq. This uses a temporary SQLite database and makes billable provider requests. Inspect usage for fallback responses. Update the README with actual results.
- Protect public guest and chat routes with rate limits before sharing widely. Use a limited Groq project key. Never share admin credentials. Give evaluators guest access or a dedicated test login.
- Verify the deployment stays reachable through the competition window. Submit the public GitHub and live URLs with your three-line summary. Review ARCHITECTURE.md and be prepared to explain the code and remaining failures.
