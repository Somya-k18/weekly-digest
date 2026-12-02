# Weekly Digest: your own automated newsletter

Every week this project reads RSS feeds, asks a free Gemini model to pick and summarize the best items, builds a styled HTML newsletter, emails it to you, and saves it to an online archive. It runs on GitHub's servers, so your computer doesn't need to be on.

**Cost: free.** It uses GitHub Actions, GitHub Pages, Gmail, and Gemini's free API tier.

```
 GitHub Actions (every Monday)
        │
        ▼
 RSS feeds ──► digest.py ──► Gemini (pick + summarize) ──► HTML newsletter
 (config.yaml)                                               │        │
                                                             ▼        ▼
                                                       your email   docs/ archive
                                                                    (GitHub Pages)
```

**Why the links are trustworthy:** the AI only chooses from items that really came out of the feeds. Every link in the newsletter is copied from the feed by the script, never written by the AI.

## Files

| File | What it does |
|---|---|
| `config.yaml` | **The only file you edit for a new topic:** name, topics, feeds, keywords, reader profile |
| `digest.py` | Collect → summarize → render → email → archive (no need to touch) |
| `.github/workflows/weekly-digest.yml` | The schedule and the "Run workflow" button |
| `requirements.txt` | One dependency (PyYAML) |
| `docs/` | Archive web pages (created automatically, served by GitHub Pages) |
| `data/seen.json` | Remembers featured links so they don't repeat (created automatically) |

---

## Part 1: One-time setup (about 30-40 minutes)

You can do all of this in the browser. No installs needed.

### Step 1: Get a Gemini API key (free)
1. Go to **https://aistudio.google.com** and sign in with a Google account.
2. Click **Get API key** → **Create API key**.
3. Copy the key and keep it private. It goes into GitHub in Step 4.

### Step 2: Create a Gmail App Password
This lets the script send email without your real password.
1. Open your Google Account → **Security**.
2. Turn on **2-Step Verification** if it isn't already on.
3. Search for **App passwords** in the account search bar and create one named `weekly-digest`.
4. Copy the 16-character password. Spaces don't matter.

If App passwords aren't available for your account (some work accounts, or Advanced Protection), use a different Gmail address. The email step is optional, since the web archive works without it.

### Step 3: Create the GitHub repository
1. On github.com click **New repository**. Name it e.g. `weekly-digest`.
2. Choose **Public**. GitHub Pages is free only for public repos, and nothing secret is stored in the repo because keys live in Secrets.
3. Upload all the project files, keeping the folder structure. The folder `.github/workflows/` must contain `weekly-digest.yml`. If drag-and-drop skips hidden folders, use **Add file → Create new file**, type `.github/workflows/weekly-digest.yml` as the file name, and paste the contents.

### Step 4: Add your secrets
Repo → **Settings → Secrets and variables → Actions → New repository secret**. Add:

| Secret name | Value |
|---|---|
| `GEMINI_API_KEY` | the key from Step 1 |
| `GMAIL_ADDRESS` | the Gmail address that sends the newsletter |
| `GMAIL_APP_PASSWORD` | the app password from Step 2 |
| `EMAIL_TO` | *(optional)* where to deliver it; comma-separate several addresses. Defaults to `GMAIL_ADDRESS` |

### Step 5: Let the job save issues
Repo → **Settings → Actions → General → Workflow permissions** → choose **Read and write permissions** → Save.

### Step 6: Turn on the web archive
Repo → **Settings → Pages** → Source: **Deploy from a branch** → Branch: `main`, folder: `/docs` → Save. Your address will be `https://YOUR-USERNAME.github.io/weekly-digest`. Paste it into `pages_url` in `config.yaml` if you want a "View online" link in the email.

### Step 7: Test it
1. Repo → **Actions** tab → **Weekly Digest** → **Run workflow**.
2. Wait 2-5 minutes. A green tick means success and the email should arrive.
3. If it fails, open the run and read the red step. See Troubleshooting below.

From now on it runs by itself every Monday at 09:00 India time.

### Optional: preview the design on your computer
```bash
pip install pyyaml
python digest.py --demo        # writes preview.html with sample data, no API key or internet needed
```
Open `preview.html` in a browser to check colours and layout before spending any API calls.

---

## Part 2: Customize this newsletter

All in `config.yaml`:

- **Add or remove a feed:** edit the `feeds:` list of a topic. Use `filter: true` for broad feeds (Hacker News, Product Hunt) so only keyword matches get through.
- **Add a topic:** copy an existing topic block, change the name, emoji, description, keywords, and feeds.
- **Change length:** `items_per_topic` (default 4), `days_back` (default 8).
- **Change the schedule:** edit the `cron:` line in `.github/workflows/weekly-digest.yml`. Cron uses UTC, so India time is UTC + 5:30. Examples: `"30 3 * * 1"` = Monday 09:00 IST; `"30 1 * * 0"` = Sunday 07:00 IST.
- **Add a YouTube channel:** the feed URL is `https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID`. Find the channel ID on the channel's page → *About* → *Share channel* → *Copy channel ID*.
- **Change the AI model:** `model:` in `config.yaml`. Look for a current Flash model with a Free Tier at https://ai.google.dev/gemini-api/docs/pricing.

---

## Part 3: Reuse this for any other topic (the repeatable recipe)

The setup in Part 1 is a one-time cost. After that, a new newsletter is mostly editing `config.yaml`.

**Option A: a separate newsletter in its own repo (cleanest)**
1. In your finished repo go to **Settings → tick "Template repository"**.
2. For a new topic click **Use this template → Create a new repository**.
3. Edit `config.yaml`:
   - `newsletter_name`
   - `reader_profile`: who it's for, so "how you can use it" is relevant
   - `topics`: sections, each with `description`, `keywords`, and `feeds`
   - `pages_url`
4. Repeat Steps 4-7 (secrets, permissions, Pages, test). You can reuse the same Gemini key and Gmail app password.
5. Adjust the cron time if you don't want two emails at the same minute.

**Option B: several newsletters in one repo**
1. Copy `config.yaml` to `config-fitness.yaml` and edit it.
2. Copy `weekly-digest.yml` to `weekly-fitness.yml`, change its `name:`, its cron time, and the command to `python digest.py --config config-fitness.yaml --out-dir docs-fitness`.
3. Change `git add docs data` to `git add docs-fitness data` in the new workflow.

### Checklist for choosing feeds for a new topic
1. **Find 4-8 sources:** official blogs, release pages, good newsletters, YouTube channels, subreddits.
2. **Find the RSS URL:** try adding `/feed`, `/rss`, or `/feed.xml` to a blog's address, or look for the RSS icon. GitHub releases use `https://github.com/OWNER/REPO/releases.atom`.
3. **Test the feed:** paste the URL in your browser. If you see XML, it works.
4. **Broad sources get `filter: true`** with keywords that fit your topic.
5. **Run `--demo`, then run the workflow once,** and check the logs for lines like `skipped feed`. Replace dead feeds.

---

## Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `GEMINI_API_KEY is not set` | Secret name is misspelled or missing in Step 4 |
| `Gemini request failed: HTTP 404` | The model name is outdated. Update `model:` in `config.yaml` |
| `HTTP 429` | Free-tier rate limit. The script retries. If it keeps failing, raise `pause_seconds` or lower `items_per_topic` |
| `No items found for any topic` | All feeds failed or are older than `days_back`. Check feed URLs and the log lines starting with `! skipped feed` |
| Email not received | Check spam, confirm the app password, and look for "Email skipped" in the log |
| `Permission denied` on the final `git push` step | Step 5 (Read and write permissions) was missed |
| Archive page shows 404 | Step 6, or wait a few minutes after the first run |
| One feed always skipped | Some sites (Reddit especially) block cloud servers. Remove it or find another source |
| Newsletter stops arriving after a long time | GitHub can pause scheduled workflows in repos with no activity. Open Actions and re-enable the workflow. The weekly archive commits normally count as activity |

## Good to know
- **Pricing labels are best-effort.** The AI only sees short feed snippets, so "Free/Freemium/Paid" can be wrong or "Unknown". Confirm on the tool's pricing page before relying on it.
- **Free Gemini tier data:** Google's pricing page says free-tier content may be used to improve its products. Don't put private information in the config or prompts.
- **Public repo:** your config and the archive are visible to anyone, so keep `reader_profile` general.
- **Limits change:** free tiers, model names, and quotas change over time, so recheck them if something that used to work starts failing.
