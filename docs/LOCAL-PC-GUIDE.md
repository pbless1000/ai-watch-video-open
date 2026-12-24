# Running AI Watch Video on your own computer

> The same guide, as a page that opens in any web browser, is in the download:
> `For Mac/Mac guide - open me first.html` and `For Windows/Windows guide - open me first.html`.

No developer skills needed: you download a folder, double-click an installer
once, then double-click **Start AI Watch Video** whenever you want to use it.
It opens a numbered menu.

## Will links work at home?

**Usually, yes.** YouTube, TikTok and Instagram block the Claude cloud computer
because it sits in a data centre. Your home internet connection isn't one, so
the sites treat the tool like a normal viewer. Three things to know:

- **Instagram** often asks you to be signed in, even at home. In the menu,
  choose **Settings → Use my browser's sign-in** and pick the browser where
  you're signed in to Instagram.
- **Age-restricted YouTube videos** need the same browser sign-in setting.
- **Very heavy use** (many downloads in a row) can trigger a temporary limit.
  It clears on its own after a while.

## Does it need the internet?

- **To install:** yes, once. It downloads about 5 GB: the tool's parts and all the speech models, including Frame level's larger one.
- **To watch a video file on your computer:** no. Everything runs on your computer, even offline.
- **To watch a link** (YouTube, TikTok, Instagram…): yes, to download the video. After that it works offline.
- **To have Claude read the results and write notes:** yes, because Claude itself runs online.

## What your computer needs

- Windows 10 or 11, or a Mac with macOS 10.15 (Catalina) or newer: Intel or Apple Silicon, including older Intel Macs such as a 2012 MacBook Pro
- About 7 GB of free space and 8 GB of memory (more is better)
- No graphics card needed
- Speed: roughly 30–90 minutes per hour of video at Word level on a recent computer;
  an older one, such as a 2012 MacBook Pro, may take 2–3 times as long
  (on a recent computer, a 1-minute video takes about a minute)

## Step 1: Download the folder (both Windows and Mac)

1. Go to **github.com/pbless1000/ai-watch-video-open**.
2. Click the green **Code** button, then **Download ZIP**.
3. Unzip it:
   - **Windows:** right-click the downloaded ZIP → **Extract All…** → **Extract**.
   - **Mac:** double-click the ZIP.
4. In the unzipped folder, open **For Mac** or **For Windows**. Each has its
   installers, a **Start AI Watch Video** file, and a guide page you can
   double-click to read in your web browser. The `tool` folder holds the
   program itself, shared by both; you don't need to open it.

Keep this folder somewhere permanent, such as Documents, so it isn't deleted
with your downloads.

## Step 2 (once): Install

### Windows

There are two Windows installers. To check which Windows you have: press the
**Windows key**, type **winver**, press **Enter**. The window that opens says
**Windows 10** or **Windows 11**.

- **Windows 10** → **Install - older Windows PC (Windows 10).bat**. It downloads
  everything directly and needs no admin rights. It also works on Windows 11,
  so if you're unsure, use this one.
- **Windows 11** → **Install - newer Windows PC (Windows 11).bat**. It uses
  Windows' own app installer (winget).

**Newer Windows PC:**
1. Double-click **Install - newer Windows PC (Windows 11).bat**.
2. If a blue box says *"Windows protected your PC"*, click **More info →
   Run anyway**. This appears for any script downloaded from the internet.
3. Click **Yes** if Windows asks for permission to install Python, ffmpeg
   and Deno.
4. If it says *"Python was just installed… run this installer again"*, close
   the window and double-click **Install - newer Windows PC (Windows 11).bat** again.
5. Wait until it says **Done** (about 10–20 minutes).

**Older Windows PC:**
1. Double-click **Install - older Windows PC (Windows 10).bat**.
2. If a blue box says *"Windows protected your PC"*, click **More info →
   Run anyway**.
3. Wait until it says **Done** (about 15–40 minutes). Nothing to click in between.

### Mac

There are two Mac installers. To check which one you need: Apple menu (top-left)
→ **About This Mac**. If it says **Processor … Intel**, use the older-Mac one;
if it says **Chip Apple M1** (or M2, M3…), use the newer-Mac one. If you pick
the wrong one, it tells you and stops.

**Older Mac (Intel), e.g. a 2012 MacBook Pro on macOS Catalina:**
1. Right-click **Install - older Mac (Intel processor).command** → **Open** → **Open**.
   The Mac asks this the first time for anything downloaded.
2. A **Python installer** window opens. Click **Continue**, **Agree** and
   **Install**, type your Mac password, and when it says the installation was
   successful, close it and press **Enter** in the installer's Terminal window.
3. Wait until it says **Done** (about 15–40 minutes on an older Mac).

**Newer Mac (M1 or later):**
1. Right-click **Install - newer Mac (Apple M1 chip or later).command** → **Open** → **Open**.
2. If it says the Mac first needs **Homebrew**, follow the three steps it
   prints: copy the command from brew.sh, paste it into Terminal, press Enter,
   and type your Mac password when asked (nothing appears while you type).
   Then open the installer again.
3. Wait until it says **Done** (about 10–20 minutes).

## Step 3: Use it (every time)

Double-click **Start AI Watch Video** in the **For Mac** or **For Windows** folder.
The menu appears:

```
  1. Watch a video file on this computer
  2. Watch a video from a link (YouTube, TikTok, Instagram...)
  3. My watched videos
  4. Settings
  5. Check the installation
  6. Help
  7. Exit
```

Type a number and press Enter:

- **1:** a window opens so you can pick a video on your computer.
- **2:** paste a link (right-click usually pastes) and press Enter.
- When it finishes, choose **Open the results folder**, or **Make a small zip
  to upload to Claude**. Attach that zip in a Claude chat and Claude writes
  your notes, as it does in the cloud.

Results are saved in the `watched` folder, inside AI-Watch-Video, with one folder per
video.

## Updating later

Download the ZIP again (Step 1), then copy your old `watched` folder into the
new download so you keep your results. Run the installer again only if the
new version asks you to.

## If something goes wrong

Choose **5. Check the installation** in the menu. It lists anything missing.
You can also send Claude a screenshot or copy of the message, and Claude will
tell you what to do. These installers were written and checked on the cloud
computer, not on a real Windows PC or Mac, so the first run may need a small
fix.
