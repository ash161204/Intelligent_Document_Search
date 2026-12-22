# Put TechFix online

One container ([Dockerfile](../Dockerfile)) holds the website and the API, so any host that runs a Dockerfile with 512 MB of memory will do. These steps use Railway for the app and Neon for the database. Both have a free plan.

## 1. Database: Neon

1. Create a project at [console.neon.tech](https://console.neon.tech). Choose the Singapore region.
2. Click **Connect**, turn **Connection pooling** off, and copy the connection string (`postgresql://...`).

TechFix creates its own tables the first time it starts.

## 2. App: Railway

1. At [railway.com/new](https://railway.com/new), choose **GitHub Repository** and pick this one. Railway finds the Dockerfile by itself. The first start fails until the variables below are there.
2. Under **Variables**, add:

| Name | Value |
|---|---|
| `DATABASE_URL` | the string from Neon |
| `GROQ_API_KEY` | from [console.groq.com/keys](https://console.groq.com/keys) |
| `COOKIE_SECURE` | `true` |
| `CLIENT_IP_HEADER` | `X-Real-IP` |
| `MAX_DATABASE_MB` | `800` (Neon's free limit is 1 GB) |
| `MAX_MANUALS_PER_USER` | `5` |
| `MODEL_THREADS` | `1` |

3. Under **Settings**: choose the Singapore region if it's offered, set the healthcheck path to `/api/health`, and turn **Serverless** on, so the app sleeps when nobody uses it.
4. Under **Settings → Networking**, click **Generate Domain**. That is the public address.

Optional: `LANGSMITH_TRACING` = `true` and `LANGSMITH_API_KEY` record every agent step at [smith.langchain.com](https://smith.langchain.com). This sends conversations and manual passages to LangSmith, so leave it off when other people use the site.

## 3. Check it

```bash
python scripts/smoke.py https://YOUR-ADDRESS.up.railway.app
```

This starts as a guest, waits for the sample manuals, searches one, and deletes the guest. The very first start takes a few minutes to read the samples; after that they are saved.

Share `https://YOUR-ADDRESS.up.railway.app/demo`: it opens the site as a guest, with no sign-up. Every later push to `main` puts the new version online.

## Good to know

- After a quiet period, the first visit is slow or shows an error once, because the server has to start. Reload the page.
- Groq's free limits are small. `AI_TURNS_TOTAL` (70 a day), `AI_TURNS_PER_USER` (20 a day) and `AI_TURNS_PER_GUEST` (10 a day) share them out. When they run out, search still works.
- If the app runs out of memory, move the same container to a host with 1 GB.
- At most 20 guests an hour can start from one address (`GUESTS_PER_HOUR`).
- There is no "forgot password" and no email verification yet.
