# Getting videos into AI Watch Video

AI Watch Video accepts two kinds of input:

1. **A video file** you upload from your computer or phone.
2. **A link** to YouTube, TikTok, Instagram, or [about 1,800 other sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).

## What works today (tested September 2026)

| Input | Works from the Claude cloud computer? |
|---|---|
| Uploaded video file | **Yes** |
| YouTube link | No: YouTube refuses ("confirm you're not a bot" / 403) |
| TikTok link | No: TikTok says "Your IP address is blocked from accessing this post" |
| Instagram link | No: Instagram answers "429 Too Many Requests" |
| Internet Archive and many smaller sites | Yes |

**Why the big three refuse:** they block requests from data-centre computers (the cloud machine Claude works on) to stop automated downloading. On top of that, YouTube locks each video link to the internet address that asked for it, and the cloud machine's outgoing address changes between requests. The tool is ready for links; the block is on the sites' side.

## The options (none is switched on; pick any, any time)

### A. Upload the video file (works now, free)
Download or save the video on your own device, then attach it in the Claude chat.
- **Good:** works for every site, no accounts, nothing to pay, nothing to set up.
- **Bad:** an extra step on your side for each video.

### B. Login data ("cookies") from a spare account (free)
When you're signed in to YouTube or Instagram in your browser, the browser holds a small file of login data called cookies. Giving the tool a copy lets its requests look like they come from a signed-in person.
- **How:** sign in to a *spare* Google (or Instagram) account in your browser, export its cookies with a browser add-on, and store the file as a secret in the cloud environment settings. Claude would walk you through it and never needs your password.
- **Good:** free; often enough for Instagram, sometimes for YouTube.
- **Bad:** the sites may flag or suspend the account, so **never use your main account**. Cookies expire every few weeks and must be refreshed. It may still fail on YouTube because of the changing internet address. It helps TikTok less, since TikTok blocks by address.

### C. A proxy (paid)
A **proxy** is a middleman internet connection. The cloud computer sends its request to the proxy company, and the proxy fetches the video for it, so the website sees the proxy's address instead of the data-centre one. A **residential** proxy uses ordinary home internet connections, so the sites treat the request like a normal viewer's. A **"sticky"** proxy keeps the same address for the whole download, which fixes YouTube's changing-address problem.
- **How:** sign up with a proxy company, get a proxy address (it looks like `http://username:password@host:port`), and store it as the environment variable `AIWV_PROXY` in the cloud environment settings. The tool then uses it automatically.
- **Cost:** usually billed per amount of data. As a rough guide, a 10-minute 720p video is about 50–150 MB. Prices vary a lot between companies, so compare current pricing before signing up.
- **Good:** the option most likely to work for all three sites, every time.
- **Bad:** it costs money; the proxy company can see what you download; and quality varies between companies.

### D. Run the tool on a computer at home (free, later)
The block is against data-centre addresses, and a home internet connection isn't one. If the tool later runs on a home computer, or behind your own web app on a normal connection, links would usually just work.
- **Good:** free, reliable, no account risk.
- **Bad:** needs a computer that stays on, and some setup. This fits the future web app stage.
