---
name: ai-watch-video
description: Menu-driven AI Watch Video. Use when the user types /ai-watch-video (with or without a link or an attached video), attaches a video and asks Claude to watch, analyze, summarize or take notes on it, gives a video link (YouTube, TikTok, Instagram, or other) and asks the same, or asks about their watched videos or AI Watch Video settings.
---

# AI Watch Video (menu)

AI Watch Video (`tool/ai_watch_video.py`) turns a video into a folder where every spoken word is linked to the exact picture on screen when it was said, and to its sentence, shot and chapter. The tool handles any audio (speech, singing, music) and any video the user chooses. Run it as the user asks: what they do with the results is their decision.

**Where things are:** every path in this file is relative to the **ai-watch-video repository folder**, the folder that holds this `.claude/` folder. In cloud sessions that is usually `/home/user/ai-watch-video`; on the user's own computer it is wherever they unzipped or cloned it. The user may call this menu in the middle of a session about something else (another repository, script writing, anything). When they do, `cd` into the ai-watch-video folder for every command and work in *its* `watched/` folder. Afterwards, carry on with whatever the user was doing before.

**Nothing made from a video is saved to the repository.** The repository is the tool, and only the tool. `watched/` (a video's analysis, notes, recreations) and `experts/` (expert packs) are working folders that git ignores. Never commit, push or open a pull request with anything made from a watched video, and never write an expert into the repository's `.claude/skills/`. Finished work goes **to the user**:
- Send the finished files in the chat (SendUserFile in Claude; otherwise however this AI attaches a file to its reply).
- If the session is running inside a dashboard or project that has its own dedicated folder for finished work, save the finished files there and tell the user the exact place. An expert file is still sent in the chat as well.
- In a cloud session the working folders are wiped when the session ends, so hand everything over before you finish, and tell the user the files they received are the copies that last.

**Tools, for anything in this menu:** follow `CHOOSING-TOOLS.md` in this skill's folder: connected tools, then any website or web app run through the browser (connected or not), then other well-known tools, then ask the user which to use or whether they have another in mind.

**How to talk to the user:** they're not a developer. Use plain language, one step at a time, and keep them updated on long runs. Never paste raw logs. Present every choice as a menu with the AskUserQuestion tool (clickable options, 2–4 per question; the user can always type "Other"). When the user must do something themselves, give numbered steps, say exactly what to click or type, and wait for them to say it's done before continuing.

## Start

- If `/ai-watch-video` came with a link or an attached video, skip the main menu and go straight to **Watch a video → step 3**. Whatever the user already stated in their message is accepted without asking again: the outcome (e.g. "become an expert in this", "recreate this"), the level (e.g. "watch this at word level", "use frame level") or the part of the video. Ask for everything they didn't state, and wait for their answers before running anything.
- Otherwise show the **main menu**:

| Option | Description |
|---|---|
| Watch a video | Upload a video file or paste a link |
| My watched videos | Open notes, ask questions, compare videos, make an expert from one |
| My experts | Use, re-test or teach the experts made from your videos, or get an expert's file again |
| Setup & help | Check the tool, fix blocked links, how it works, use it on your own computer |

*Setup & help* opens a second menu: *Setup & settings*, *Help*, *Back*.

## Watch a video

1. **Menu:** "How do you want to give me the video?" Options: *Upload a file from my device*, *Paste a link*.
2. Guide them:
   - **Upload:** "Tap the attach button (paperclip or +) next to the message box, choose the video, and send it." The attachment arrives as a path such as `@"/root/.claude/uploads/.../clip.mp4"`.
   - **Link:** "Paste the link in the message box and send it."
3. **⛔ STOP — ASK BEFORE RUNNING (unless the user already chose).** Choose the outcome, the level and the part of the video.
   - **If the user already stated one of these in their message** (e.g. "make me an expert from this", "watch this at word level", "use frame level"), accept that choice and don't show its menu again. Still ask for the ones they didn't state.
   - **For anything the user did NOT state**, you **must** show its menu and wait for their answer before running `ai_watch_video.py`. Do not pick on their behalf, do not default silently, do not start processing until they have chosen.
   
   First read the measured scores from `benchmarks/test-videos/levels_benchmark.json` (fields `accuracy_score` and `seconds_per_minute`). Then show menus using AskUserQuestion for anything the user hasn't already specified:
   - **"What do you want to end up with?"** (the outcome; skip if the user already said). Always show each option **with its description**, so the user knows what they're choosing before the watching starts:
     - *Expert knowledge*: "I learn everything the video teaches and hand you an **expert file**.
       **What you get:** one file named `expert-<topic>.zip`. It is a **skill**: a small set of plain-text instruction files (the main one is called `SKILL.md`) that teaches an AI how to do this job. 'Skill' is the name Claude, ChatGPT and Gemini all use for instructions you can add to them, and all three accept this `.zip` as it is, so you don't need to unzip it.
       **What it's for:** add the file to an AI and it can work the way the video teaches: do the task for you, walk you through it step by step, check your ideas against the method, and answer your questions about it. You never have to rewatch the video or explain it again.
       The file is yours to keep, reuse in any chat and share with others. Once you have it, I'll ask where you want to use it and set it up for you."
     
     Always say both things, in beginner's words: **what the user is getting** (a skill, as one `.zip` file) and **what it is for**. Explain the word "skill" the first time you use it. If the menu's description box is too small for all of it, put the full text in your message just above the menu and a short version in the box.
     - *Recreate the video*: "I open the video up to its full skeleton (every cut, shot, camera move, text, colour, sound and line, measured to the frame), then remake it 1:1 or with the changes you pick, with the tools you choose, and check the remake against the original before you get it. You get the finished files."
     - *Notes only*: "I watch it and hand you the summary, the full transcript and a scene-by-scene description as files. You can still ask for an expert or a recreation afterwards, in this same chat."
     
     The outcome decides what is built after the watching (steps 9–10). The user can change it or add another while the session lasts.
   - **"Which detail level?"** (skip if the user already named one) Put each level's accuracy score and speed in its description. **For short-form videos (under ~3 minutes, especially 9:16 vertical content like TikTok, Reels, Shorts), recommend Frame level** — these videos are fast-paced with rapid cuts, and frame level captures every 0.5 seconds instead of every 1–5. The processing time is short anyway since the video is short.
     - *Word (recommended for most videos)*: word-to-frame alignment, every word matched to the exact picture on screen. One frame per second.
     - *Frame (recommended for short-form / 9:16)*: every frame checked, largest speech model; one frame every 0.5 seconds, catches rapid cuts and fast action. Slowest per minute but short videos finish quickly.
     - *Scene*: a quick skim with key pictures per shot; less precise, and small movements can be missed.
     - *Sentence*: pictures matched to whole sentences.
   - **"Which part of the video?"** (skip if the user already specified a time range) Options: *The whole video*, *Only part of it*. For "Only part of it", ask for the start and end times, e.g. 1:30 and 3:45.
4. **Check the tool is installed** (silently; only mention it if it has to install):
   ```bash
   python3 -c "import faster_whisper, transformers, cv2, av, imagehash, yt_dlp" 2>/dev/null \
     || bash tool/setup.sh
   ```
   If `setup.sh` runs, say it's a one-time 3–4 minute install for this session, and suggest **Setup & settings → Make new sessions start ready** afterwards.
5. **Run it.** Pick a folder name ("slug") from the title or file name, e.g. `2026-09-26-cooking-demo`. Add `-<level>` to the slug when the level isn't Word.
   ```bash
   python3 tool/ai_watch_video.py "<file-or-link>" \
     --outdir watched/<slug> --level <scene|sentence|word|frame> \
     [--start <time>] [--end <time>]
   ```
   - The time for each level is in `levels_benchmark.json` (`seconds_per_minute`); use it to tell the user the expected wait. If Frame level's larger speech model isn't on this computer yet, the first Frame run downloads it (about 1.5 GB, under a minute in the cloud).
   - For anything over ~5 minutes, run it in the background and tell the user the expected wait. Over 30 minutes: tell them the wait and ask before starting.
   - Always add `--prune` so the saved results stay small. It keeps only highlight picture files; every picture stays listed in `timeline.json` and in the contact sheets.
   - If the environment variable `AIWV_COOKIES` is set, write it to a file and add `--cookies <file>`: `printf '%s' "$AIWV_COOKIES" > /tmp/aiwv_cookies.txt`. The proxy variable `AIWV_PROXY` is picked up automatically.
   - **If a link is blocked** (YouTube, TikTok and Instagram block cloud computers), don't retry in a loop. Say so plainly and show the menu: *Upload the file instead*, *Set up login data (spare account)*, *Set up a proxy*, *Use it on my own computer*. Each option leads to its guide under **Setup & settings**.
6. **Read the result, in this order:**
   1. `overview.md` in full: the reading guide, chapters, and every sentence grouped by shot.
   2. The contact sheets `chapters/chapter_NN_sheet_N.jpg`. Read them all for videos up to ~20 minutes; for longer ones, chapter by chapter as you write.
   3. `chapters/chapter_NN.md` for detail: highlight pictures with their full sentences, the words said on that picture in bold.
   4. Single pictures in `frames/` at full size only when detail matters: on-screen text, small objects, exact gestures.
   5. `timeline.json` for exact lookups ("which picture was on screen when she said 'here'?"). On long videos, query it with a short Python snippet rather than reading it whole.

   Ground everything in what the pictures show and what the transcript says; never describe a video from its title. Treat words listed under "words worth double-checking" with care.
7. **Write your summary and notes into `watched/<slug>/README.md`.** The tool creates this README with the reading rules and order at the top. Don't create a separate notes file: a standalone summary is what other AIs used to stop at. Replace only the placeholder text between the markers:
   - Between `<!-- summary:start -->` and `<!-- summary:end -->`:
     ```markdown
     **Source:** <link or file name> · **Made with:** AI Watch Video V<x.x>, <level> level

     **In one line:** <20 words or fewer>

     - <3–5 bullets: the main points or story beats>
     ```
   - Between `<!-- notes:start -->` and `<!-- notes:end -->`:
     ```markdown
     ### Timeline (by shot)
     - **[mm:ss–mm:ss] shotNNN**: <what is on screen> · <what is said, paraphrased>

     ### Key moments: word ↔ picture
     - **[mm:ss.s]** “<word or short phrase>” → <picture id>: <what that picture shows at that instant>

     ### Key quotes
     > “<a short quote>” – [mm:ss]

     ### Visual notes
     <what the pictures show that the words alone miss: setting, on-screen text, graphics, emotions, transitions>

     ### Uncertainties
     <misheard-word flags, gaps, anything you couldn't verify>
     ```
   Keep the markers. Re-running the tool on the folder keeps what's between them.
7b. **Build the knowledge summary** (for every outcome):
   ```bash
   python3 tool/build_knowledge.py watched/<slug>
   ```
   This produces `watched/<slug>/knowledge.md` — a single file with the notes, full transcript by shot, key-frame index, and uncertain words. It is the base for the expert and the recreation, and one of the files a *Notes only* user receives.
7c. **Build the visual scene breakdown** so the knowledge covers what the video SHOWS, not just what it says:
   - Create `watched/<slug>/scenes.md`.
   - View **every** contact sheet (`chapters/chapter_NN_sheet_N.jpg`). For each chapter, write a scene-by-scene breakdown covering:
     - **Setting and background:** where the scene takes place (room, studio, outdoors, screen share, etc.), colours, lighting, notable objects.
     - **People and actions:** who is on screen, what they are doing with their hands and body (talking to camera, typing, pointing, chopping, stirring, walking), clothing, expressions.
     - **Camera:** angle (close-up, medium, wide, over-the-shoulder, screen recording), movement, transitions.
     - **On-screen text and graphics:** titles, captions, UI elements, logos, overlays, pop-ups.
     - **Props and objects:** tools, ingredients, devices, products — anything visible that matters.
   - Open individual frames from `frames/` at full size when a contact-sheet thumbnail is too small to read text, see detail, or identify an object.
   - Tie each scene description to its shot range and timestamp so it cross-references with the transcript in `knowledge.md`.
   - Format:
     ```markdown
     # <video title> — Visual Scene Breakdown

     Made from contact sheets and key frames. Cross-reference with knowledge.md for the full transcript.

     ## Chapter 01 (00:00 – mm:ss)

     **[00:00–00:30] shots 1–5 — <short label>**
     Setting: <where>. Camera: <angle/type>.
     <Person/action description>. <On-screen text/graphics>. <Notable objects>.

     **[00:30–01:15] shots 6–12 — <short label>**
     ...
     ```
   - This file is typically 50–200 KB (pure text, no images). Together with `knowledge.md` it holds ~95% of the video's content without opening any images.
8. **Do not save anything to the repository.** No commit, no push, no pull request for `watched/<slug>/` or anything made from it (see the rule at the top). The results stay in the working folder for the rest of this session; what lasts is what you hand to the user in the next step.
9. **Build what the user chose in step 3 and hand it over:**
   - **Expert knowledge:** follow `BECOME-AN-EXPERT.md` in this skill's folder from start to finish: study, write the pack, certify it, pack it into one `.zip`, send that file to the user, and only then ask where they want to use it.
   - **Recreate the video:** follow `MAKING-CONTENT.md` in this skill's folder. It starts by checking whether the project you were called into has its own content framework; if it does, hand over to it. The finished files go to the user in the chat.
   - **Notes only:** send `watched/<slug>/README.md` so they can open the summary and notes straight away. Then make a zip of the results folder without the video file (`cd watched && zip -qr /tmp/<slug>-results.zip <slug> -x '*.mp4' '*.mkv' '*.webm' '*.m4a'`) and send it too. Tell them in one line that this zip is their copy: it isn't saved in the repository, and they can attach it in a later chat to carry on from it.
   
   For *Expert knowledge* and *Recreate the video*, send the results zip as well only if the user asks for it.
10. **Report and offer next steps:** give the one-line summary and TL;DR in chat, then show the menu with whatever wasn't done yet: *Ask a question or see a moment*, *Make an expert from it*, *Recreate this video* (the user can type "another video" or "done" under Other).
   - For a **specific moment**, find it in `timeline.json`, open the matching picture(s) and explain what was said and shown at that instant.
   - For **an expert**, follow `BECOME-AN-EXPERT.md`. For **recreate**, follow `MAKING-CONTENT.md`.

## Called into another project

When this menu runs inside a session or project that is about something else, AI Watch Video **watches and analyses**; the host project decides what happens next. After a video is watched (or when the user picks one from My watched videos):

- Give the **exact results folder** (absolute path, e.g. `/home/user/ai-watch-video/watched/<slug>/`) and state that its `README.md` must be read first, and the full analysis read from start to finish as it requires. Do that reading before using the video.
- If the host project has **its own frameworks or instructions** for creating or recreating content (in its `CLAUDE.md`, its own skills, memory/context folders or session instructions), recreate or create **with those only**, using the video's analysis as source material. Don't use AI Watch Video's recreate steps there. Details: section 0 of `MAKING-CONTENT.md`.
- If the host project or dashboard has **its own dedicated folder for finished work**, save the finished files there and tell the user the exact place. Nothing goes into the ai-watch-video repository either way.

## My watched videos

List the folders in `watched/` (newest first, each with the **In one line** summary from its `README.md`; for folders from before V3.5 that still have a `notes.md`, use its one-line summary). Results aren't stored in the repository, so this list holds what was watched on this computer, or earlier in this cloud session. If the video the user means isn't there, ask them to attach its results zip (unzip it into `watched/`), or watch it again.

Then show the menu: *Open notes or ask a question*, *Make an expert from a video*, *Recreate a video*, *Compare two videos* (Back under Other). *Make an expert* follows `BECOME-AN-EXPERT.md` in this skill's folder; *Recreate* follows `MAKING-CONTENT.md`. Answer from the results in the folder; no re-run is needed.

**How to read a video's results (mandatory):** When the user picks any option that requires understanding what a video contains — opening notes, asking a question, comparing, evaluating, or making a decision based on a video — you **must** read the full results, not just the quick summary. Follow this order:

1. Read `README.md` in the video's folder first: it lists the files and the reading order for that video, then the quick summary and Claude's notes.
2. Read `overview.md` **in full** — the complete transcript organised by shot. This is where you learn everything that was said, start to finish.
3. Read **every** `chapters/chapter_NN.md` file — the detailed breakdowns with highlight pictures and word-to-frame alignment. Do not skip chapters that seem less relevant.
4. View **all** contact sheets (`chapters/chapter_NN_sheet_N.jpg`) — the visual record of what was shown on screen.
5. Open individual frames from `frames/` when detail matters: on-screen text, quality assessment, specific objects or gestures.
6. Query `timeline.json` with a short code snippet for precise lookups ("which picture was on screen when they said X?"). Do not read it whole on long videos.

The quick summary in `README.md` is only for listing and recognising videos. Like Claude's notes, it is a compressed companion that loses most detail. **Neither is ever sufficient for answering substantive questions about a video.** (Older folders may still contain a `notes.md`: the same rule applies.)

**Fast path:** if the folder has a `knowledge.md`, read it first — it has the notes, full transcript by shot, key-frame index, and uncertain words in one file. If it also has a `scenes.md`, read that too — it describes what every scene LOOKS like (setting, actions, camera, on-screen text, props). Together they cover ~95% of the video without opening any images. Use the full reading order above when these files are missing, or when you need to view pictures or do exact word-to-frame lookups from timeline.json.

## My experts

Follow the **My experts** section of `BECOME-AN-EXPERT.md` in this skill's folder.

## Setup & settings

Menu: *Check that everything works*, *Make new sessions start ready*, *Fix blocked links*, *Back*.

- **Check that everything works:** run the install check from step 4, then process `benchmarks/test-videos/sync-test/sync_test.mp4` into a scratch folder and score it with `python3 benchmarks/test-videos/score_sync.py benchmarks/test-videos/sync-test/answer_key.json <folder>/timeline.json`. Expect 8/8. Report the result in one line.
- **Make new sessions start ready** (the user does this once). Guide:
  1. "Open this file on GitHub: `tool/setup.sh` in your project, then click the **Copy raw file** button (two overlapping squares, top-right of the file)."
  2. "In this app, click the **environment name** at the top of the session, then **Edit**."
  3. "Paste into the **Setup script** box and click **Save**."
  4. "The next new session runs it once (3–4 minutes); after that, sessions start with everything installed."
- **Fix blocked links.** Menu: *Login data from a spare account*, *A proxy*, *Use it on my own computer*, *Back*. Read `docs/VIDEO-SOURCES.md` and walk through the chosen option:
  - **Login data (cookies):** explain that it works best for Instagram and sometimes YouTube, and that a spare account is safer than a main one. Then:
    1. Sign in to the spare account in Chrome or Firefox on a computer.
    2. Install a cookie-export add-on (for example "Get cookies.txt LOCALLY") from the browser's official add-on store.
    3. On youtube.com (or instagram.com), click the add-on and export `cookies.txt`.
    4. Open the file and copy all its text.
    5. In the environment settings (environment name → **Edit**), add an environment variable named `AIWV_COOKIES` and paste the text as its value. Save, then start a new session.

    Never ask the user to paste the cookies or a password into the chat.
  - **Proxy:** explain in one sentence what it is and that it costs money. Guide:
    1. Sign up with a residential proxy company that offers "sticky" sessions.
    2. Copy the proxy address it gives, like `http://user:pass@host:port`.
    3. Add an environment variable named `AIWV_PROXY` with that address (environment name → **Edit**). Start a new session.
  - **Own computer:** go to Help → *Use it on my own computer*.

## Help

Menu: *How does it work?*, *Use it on my own computer*, *What do the result files mean?*, *Back*.

- **How does it work:** summarise `tool/README.md` in plain language, in a few short paragraphs.
- **Use it on my own computer:** walk through `docs/LOCAL-PC-GUIDE.md` one step at a time. First ask Windows or Mac, then give only that system's steps, confirming each is done before the next.
- **Result files:** explain README.md (start here: the reading rules, then the summary and Claude's notes), overview.md, knowledge.md, scenes.md, chapters/, frames/ and timeline.json in one line each. Add that an expert comes as one `expert-<name>.zip` file, and that none of these are stored in the repository: the user keeps the files they are handed.

## Extract a skill (now part of Expert knowledge)

There is no separate *Extract a skill* option any more. An expert already contains the repeatable step-by-step procedure, with the tool that can do each step automatically (`BECOME-AN-EXPERT.md`, step 3). If the user asks to "extract a skill" from a video, make an expert.
