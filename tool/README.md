# AI Watch Video V3.5

Lets Claude **watch and understand a whole video**: what is said (sentence by
sentence and word by word), what is on screen, and exactly how the two line
up. Works on uploaded video files and on links (YouTube, TikTok, Instagram and
about 1,800 other sites; see [../docs/VIDEO-SOURCES.md](../docs/VIDEO-SOURCES.md) for which
links work from the cloud computer today, and the options for the rest).

## The easy way to use it: menus

**In Claude (cloud):** in a Claude session on this project, type `/ai-watch-video`. A clickable menu appears:

- **Watch a video:** upload a file or paste a link.
- **My watched videos:** open notes, ask questions, compare videos.
- **Setup & settings:** check that everything works, make new sessions start ready, fix blocked links.
- **Help:** how it works, and how to use it on your own computer.

Anything you need to do yourself (pasting the setup script, adding login data or a proxy) is guided step by step. Every results folder starts with a **`README.md`**: the rule to read the full analysis, the reading order, then a quick summary and Claude's notes (timeline by shot, key word ↔ picture moments, key quotes, visual notes, uncertainties), which Claude writes after watching. Everything is saved to `watched/<name>/`. Example: `../watched/2026-09-26-duck-and-cover-60s/README.md`.

**On your own computer** (Windows 10/11, or any Mac on macOS 10.15 or newer, including older Intel Macs): see [../docs/LOCAL-PC-GUIDE.md](../docs/LOCAL-PC-GUIDE.md). Once installed, video files are processed fully offline. You download the folder, double-click the installer once, then double-click **Start AI Watch Video** for a numbered menu. At home, YouTube, TikTok and Instagram links usually work, because the blocks are aimed at data-centre computers.

## Recreating a video: skeleton and rebuild

After a watch, two more tools open the video up to its skeleton and rebuild it:

- `python3 tool/skeleton.py build <video> <results folder>` measures every cut to the frame and its kind, each shot's camera move, framing and colour look, every on-screen text (time, place, size, colours, case, edit text vs. printed on a product, captions vs. hook text) and the sound (loudness, music bed, tempo, beats, sound hits, voice-over vs. trending-sound lyrics). Claude then fills `skeleton/vision.json` shot by shot; `skeleton.py check <results folder>` refuses until nothing is empty.
- `python3 tool/recreate.py plan | captions | assemble | compare`: the shot-by-shot blueprint with the changes, captions timed to a new voice, the rebuild on the reference's exact frames with its look, text style and sound, and a match check out of 100 with a fix list.

How Claude uses them: `.claude/skills/ai-watch-video/MAKING-CONTENT.md`, section 1.

The skeleton also measures **how the subject moves** in each shot and camera segment (the camera move taken out, captions masked: direction, coming closer or moving away, bounce, or moving in place), and **what each sound hit is** at its exact time (to 0.023 s): boom, thud, whoosh, click, pop, ding, riser, or a tonal note that may belong to the music, with a flag when it sits on the music's beat. Claude adds per shot how each character or object is **made** (filmed, AI, 3D low-poly or realistic, 2D drawn in code, rigid or rigged) and how it **moves** (`build` and `motion` in `vision.json`). `recreate.py captions --script script.txt` shows the script's exact words (speech recognition mishears names).

**Known limit of the sound hits (tested Dec 2026 on a render whose 17 effects were placed by us):** the finder is reliable for booms and dings that land between words, but it misses most pops and whooshes that land on a spoken word (onsets within 0.06 s of a word start are treated as the voice), and it counts some loud word starts and music drums as hits. So "sound hits a minute" compares videos measured the same way, but it is not an exact list of effects. Splitting the voice off first (Demucs, free) and level or onset rules were tested and were still not good enough (65% of effects found, 4 times too many hits). Until a sound-event model is added, Claude confirms the effect list by ear with a second listener (the user's own Gemini key; the user allows any video through it).

One-take videos (a 3D camera flying through one world, no cuts) are measured by their **edit beats** (cuts plus every new headline or label added in the edit) and split into **camera segments** of 2.5 s or more, each with its own camera move and picture motion; Claude describes each segment in `vision.json`.

## Learning a format: teardown of many videos

One video shows one way to make a format. Five to ten top videos of the same format show the rules, the freedoms and what made them go viral:

- `python3 tool/teardown.py list.txt --out <folder>` watches (Word level) and skeletons every video in the list in a row (links or files, one per line, notes after `#`), saves its views and creator stats, and skips videos already done.
- Claude fills each video's `vision.json` (with a beat name on every shot or segment: hook, context, problem, build, reveal, proof, payoff, cta...) until `skeleton.py check` says COMPLETE.
- `python3 tool/format.py learn <folder> --name "<format>"` merges them into one **format profile** (`format/format.json` + `FORMAT.md`): every number as a median with its spread (steady = a rule, varies = a freedom), what always / usually / sometimes happens, the beat map in shares of the video, and each video's notes. Claude then writes the synthesis in `format.json` (what the format is, why they went viral, hook, script, visual and editing formulas, must-haves, freedoms, never-do, how to make any topic, tools); `format.py check` refuses until it is written, and marks a profile under 5 videos as thin.
- The profile also holds the **timeline that repeats**: for every 5% of the length, the beat most videos are in, how many agree (80%+ = a rule), and how many sound hits, edit beats and headlines land there; the same per creator with 2+ videos; frame rate; how the characters are made and move; the kinds of sound hit.
- `format.py plan <profile> --topic "..." --length 75 --out blueprint.json`: a blueprint for any new topic in the format (sound hits placed where the winners put them), ready for `render.py`.
- `format.py fit <profile> <results of one video>`: how well one video sits inside the format (score out of 100 with what is out of range); used on our own samples and videos before delivery.
- `format.py bend <profile> --to "<target niche>" --type <1-5> --out <folder>`: a **niche bend** sheet, what stays from the format, what Claude translates to the target niche, and the evidence and first test that prove the bend can work.

## Rendering: storyboard first, then the video, then the fix loop

`python3 tool/render.py stills | full | loop` turns a blueprint into a finished video:

- Each shot's picture comes from a clip or picture file, or a **code-drawn scene page** (HTML + canvas, three.js for 3D) that draws any moment on request (`window.renderFrame(t)`), so formats like 3D explainers cost no AI credits. One scene page can serve the whole video, so a one-take camera flies through one world. `tool/film.cjs` films the page frame by frame (Node with Playwright).
- `stills <blueprint> --out storyboard.jpg`: 3 stills a shot (start, middle, end) on one sheet with each shot's beat, line and text, and the reference's frame at the same moment beside ours when there is one. Look at it **before** the full render; wrong framing, colours or story order are cheap to fix here.
- `full <blueprint> --out video.mp4`: films every scene at the video's frame rate, then `recreate.py assemble` (exact cuts, transitions, captions, voice, music, sound hits, loudness). Every filmed shot is scanned for one-frame glitches (a frame unlike both neighbours while they match each other: headless software GL sometimes drops half of a big plane for one frame). They are listed in `scene-clips/glitches.json`, warned in the log and put at the top of the loop's fix list. Fix: split big planes into many segments, camera near >= 0.1, film the shot again.
- `loop <blueprint> --out <folder> --reference <results> | --format <profile>`: the **persistent mode**. Render, watch with AI Watch Video, compare (or format fit), fix, render again, round after round until it passes (match 90+, fit 85+) or the rounds run out. The loop fixes measured things itself (cut times, length, frame rate, sound hit times, caption place and size). What needs eyes or new scene code goes on a fix list sorted biggest difference first and grouped by framing, timing, colours, captions and sound; Claude fixes those, then runs it again with `--resume`.

## Detail levels

You pick one level per video (Word is the default), and you can focus on just part of a video (`--start 1:30 --end 3:45`) instead of the whole thing.
Each level's accuracy was measured on the test videos with known right answers (see `../benchmarks/test-videos/LEVELS-BENCHMARK.md`).

| Level | What it matches | Accuracy score | Words → right picture | Words timed within 0.1 s | Quick moments caught | Shot changes found | Time per minute of video |
|---|---|---|---|---|---|---|---|
| **Scene** | Each shot's key pictures ↔ what is said in it. A quick skim. | 54/100 | 62% | 12% | 40% | 100% | 20 s |
| **Sentence** | Pictures ↔ whole sentences | 67/100 | 75% | 12% | 80% | 100% | 29 s |
| **Word** (default) | **Word-to-frame alignment:** each word ↔ the exact picture on screen | 89/100 | 100% | 75% | 80% | 100% | 45 s |
| **Frame** | Every video frame checked, larger speech model | 94/100 | 100% | 75% | 100% | 100% | 116 s |

- **Scene** finds every shot, but it can pair a word with the wrong picture and miss small movements. Use it to skim, not to answer "what was on screen when they said X".
- **Word** is the best balance, and the only difference from Frame is a change lasting 2 frames (1/15 s), which only Frame catches.
- **Frame** uses a larger speech model (about 1.5 GB), which the installers and the cloud setup download in advance.

## How Claude reads a video with it

A video is organised in layers, and every layer links to the others:

```
video → chapters (about 10 min each) → shots (continuous footage between cuts)
      → sentences → words
shots → pictures ← each word names the picture that was on screen when it was said
```

| File | What it is |
|---|---|
| `overview.md` | **Start here.** A reading guide, the chapter list, and the whole transcript organised shot by shot. Text only, so cheap for Claude to read in full. |
| `chapters/chapter_NN.md` | One page per chapter: each shot's sentences, the highlight pictures with the full sentence(s) they fall in (words said on that exact picture in **bold**), and a one-line summary of the shot's other pictures |
| `chapters/chapter_NN_sheet_N.jpg` | Contact sheets: up to 48 small labelled highlight pictures on one image, so Claude can "see" a whole chapter cheaply |
| `frames/` | Every kept picture. File names hold the picture number, exact time and why it was taken, e.g. `f0007_00m03.200s_motion-peak.jpg` |
| `timeline.json` | Everything, cross-referenced, for exact lookups |

### Long videos (1 hour and more)

Every picture Claude opens uses part of its limited working memory, and a
busy 1-hour video can yield 15,000+ kept pictures. So:

- **All pictures are kept**, and every word stays linked to its exact picture: nothing is lost.
- **Highlights**: the single most informative picture in every 5 seconds is marked as a highlight. Priority order: a new shot, then a visual change, then the start or end of a movement, then a movement peak, then a routine picture. That's about 12 per minute (about 700 per hour), and these are what the contact sheets show.
- **Chapters** of about 10 minutes split at a shot change where nobody is mid-sentence, so Claude can work through a long video chapter by chapter.
- **`--prune`** deletes the non-highlight picture files after the run, which keeps the results folder and its zip small. Every picture stays listed in `timeline.json`, and re-running the video recreates them.

Measured on the 9-minute test film: 2,560 pictures kept, 112 highlights, 3 contact sheets (one per 3-minute chapter).

## How it works

| Step | What it does | Why |
|---|---|---|
| Clock | Puts audio and video on one shared clock, using each picture's own timestamp | Phone videos often have uneven frame rates; counting frames drifts |
| Pictures: routine | One every second | Nothing goes unobserved for long |
| Pictures: movement | Measured 10× a second as the *share of the picture that moves*, with camera shake and pans cancelled and grain/dust ignored. Each movement gives its start, peak(s) and settled result. | A small hand moving out of view is caught, and a whole-picture average would hide it |
| Pictures: visual change | Catches changes with no movement: slide changes, lights, colour changes | Motion detection can't see these |
| **Shots** | A *cut* is when most of the picture changes at once, even after cancelling camera movement. A *gradual* change (fade/dissolve) changes most of the picture over about a second with a still camera. Either starts a new shot, and the shot's first picture is always kept. | Groups what happens into scenes Claude can reason about |
| Duplicates | A picture is dropped only if it matches the previous one in overall look **and** region by region in colour, after lining the two up | Keeps small local changes and colour changes |
| Transcript | Whisper (`small`) on the processor | Free, no account |
| Word timing | Forced alignment re-times every word (English) | Whisper's own word times were ~0.2 s early; now ~0.03 s |
| Linking | Word → picture on screen (and the picture where a long word *started*, if different); picture → its words **and the full sentences they belong to**; sentence → shots and pictures; shot → chapter | Claude understands words in context, never as isolated dictation |

## Test results (V3.3, Word level)

| Test | Result |
|---|---|
| Timing test: 8 colour words said as a box changes colour | **8/8** words paired with the right picture; median timing error **30 ms**, worst 134 ms (one video frame is 33 ms) |
| Shot test: 3 hard cuts, 1 dissolve, 1 camera pan that must *not* count | **4/4** shot changes found (cuts to the exact frame, dissolve within 0.2 s); **0** false alarms |
| Hand-motion test: small objects moving out of view on a grainy background | Caught at start, mid-movement and the moment each disappears |
| Film clip, 60 s (*Duck and Cover*, 1951, public domain) | 131 words, 5 shots, 50 s to process |
| Full film, 9 min | 1,513 words, 141 shots, 3 chapters, 112 highlights; 6.5 minutes to process |

Speed: about **45 minutes per hour of video** on the cloud computer's processor (measured at 720p).

## How to run it

```bash
bash tool/setup.sh     # not needed once the environment setup script is in place
python tool/ai_watch_video.py "VIDEO-LINK-OR-FILE" --outdir watched/some-name [--level word] [--start 1:30 --end 3:45]
```

| Option | Default | Meaning |
|---|---|---|
| `--level` | `word` | `scene`, `sentence`, `word` or `frame` (see Detail levels). Sets the options below marked "level" |
| `--start` / `--end` | whole video | Only process this part, e.g. `--start 1:30 --end 3:45` (times stay those of the full video) |
| `--whisper-model` | level (`small`; `medium` at Frame) | Speech model. `tiny`/`base` are faster; `medium` is more accurate but much slower |
| `--chapter-minutes` | `10` | Chapter length for long videos |
| `--highlight-every` | level (`5`) | One highlight picture per this many seconds (short videos get at least 48) |
| `--prune` | off | Keep only highlight picture files after the run |
| `--vad` | off | Skip non-speech. Can help on long music-only parts, but drops singing |
| `--align` | level (`auto`; off at Scene/Sentence) | Word-timing refinement (English) |
| `--cut-threshold` | `0.55` | Share of the picture that must change at once to count as a new shot |
| `--motion-threshold` | `0.004` | Share of the picture (0.4%) that must move to count as movement |
| `--max-height` | `720` | Download resolution cap |
| `--redact START-END` | off | Optional: blank the words (keep timing) in a time range you choose; can repeat |
| `--cookies-from-browser` | off | On your own computer: use a browser's sign-in (e.g. for Instagram) |
| `--cookies` / `--proxy` | off | Ways around site blocks; see docs/VIDEO-SOURCES.md (proxy can also be set as `AIWV_PROXY`) |

## Known limits

- YouTube, TikTok and Instagram currently refuse downloads from the cloud computer; uploads work. See docs/VIDEO-SOURCES.md for the options.
- Text or titles fading in over an unchanged background are captured as pictures but are not counted as a new shot.
- Roughly 1 in 10 detected "gradual" shot changes on old, flickery film was questionable in a spot check.
- At Word level, anything that changes and changes back within 0.1 s can be missed; Frame level catches it.
- Word-timing refinement is English-only for now; other languages keep Whisper's timings (about 0.2 s early).
- Zooms and rotations can register as movement; pans and shake are cancelled.
