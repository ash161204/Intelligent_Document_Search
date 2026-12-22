# Put TechFix online

One container ([Dockerfile](../Dockerfile)) holds the website and the API, so any host that runs a Dockerfile with at least 1 GB of memory will do. These steps use Google Cloud Run for the app and Neon for the database. Both have a free allowance; Google also needs a payment card on the account.

## 1. Database: Neon

1. Create a project at [neon.com](https://neon.com). Choose the Singapore region.
2. Click **Connect**, turn **Connection pooling** off, and copy the connection string (`postgresql://...`).

TechFix creates its own tables the first time it starts.

## 2. App: Google Cloud Run

In the [Cloud Run console](https://console.cloud.google.com/run), choose **Deploy container** → **Service** → **Continuously deploy from a repository**, and connect this GitHub repository. Use branch `main` and build type **Dockerfile** at `/Dockerfile`.

| Setting | Value | Why |
|---|---|---|
| Region | `asia-southeast1` (Singapore) | next to the database |
| Authentication | Allow public access | it's a website |
| Billing | Instance-based | manuals are prepared after the upload request ends |
| Minimum / maximum instances | 0 / 1 | sleeps when unused; login limits are counted per server |
| Memory / CPU | 2 GiB / 1 | it needs about 520 MB before large manuals |
| Request timeout | 300 seconds | |
| Container port | 8080 (the default) | |

Under **Variables**, add:

| Name | Value |
|---|---|
| `DATABASE_URL` | the string from Neon |
| `GROQ_API_KEY` | your Groq key |
| `COOKIE_SECURE` | `true` |
| `BEHIND_PROXY` | `true` |
| `MAX_DATABASE_MB` | `800` (Neon's free limit is 1 GB) |
| `MAX_MANUALS_PER_USER` | `5` |
| `MODEL_THREADS` | `1` |

Then add a budget alert under **Billing → Budgets & alerts**, so a surprise cost can't go unnoticed.

## 3. Check it

```bash
python scripts/smoke.py https://YOUR-ADDRESS.run.app
```

This makes a temporary account, uploads the sample, searches it, and deletes the account. Every later push to `main` puts the new version online.

## Good to know

- After a quiet period, the first visit is slower, because the server has to start.
- Groq's free limits are small. `AI_TURNS_TOTAL` (70 a day) and `AI_TURNS_PER_USER` (20 a day) share them out. When they run out, search still works.
- There is no "forgot password" and no email verification yet.
