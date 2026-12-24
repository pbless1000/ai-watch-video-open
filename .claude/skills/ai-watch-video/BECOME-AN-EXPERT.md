# Expert knowledge (from watched videos)

Goal: after learning a video, the AI **is** a practitioner of exactly what it teaches. Example: from a video on how to do YouTube niche research, the AI becomes a YouTube niche researcher who works *that video's* way. It can do the work for the user on new cases, follow the procedure step by step (knowing which steps a tool can do automatically), explain the reasoning behind every step, judge the user's ideas against the method's criteria, teach it, and adapt when something differs from the video.

The result is an **expert file**: one `.zip` the user receives and keeps. Inside is a skill folder (`expert-<slug>/` with `SKILL.md` and its knowledge files). Claude, ChatGPT and Gemini all accept that zip as an uploaded skill, so the same file works in each. One expert can learn from several videos.

**Nothing is saved to the repository.** Build the expert in the working folder `experts/expert-<slug>/`. `experts/` is ignored by git, like `watched/`. Never commit or push an expert, its study notes or its zip, and never put one in the repository's `.claude/skills/`. The user gets the file; where it gets installed is their choice (step 6).

**Choosing tools:** follow `.claude/skills/ai-watch-video/CHOOSING-TOOLS.md` for every task that needs a tool: (1) tools connected in the session, (2) any website or web app run through Claude in Chrome, the built-in browser or computer use, connected or not, (3) well-known outside tools, then (4) ask which the user wants, or whether they have another tool in mind. Never limit a task to connected tools or to the video's tool.

Paths below are relative to the ai-watch-video repository folder. Talk to the user as described in SKILL.md: plain language, menus, one step at a time.

## 1. Agree what the expert is

Read the video's `README.md` and `overview.md` first. Then propose, with a menu:

- **Name and role**, e.g. "YouTube Niche Researcher (the <presenter/channel> method)". The slug becomes `expert-<short-name>`, e.g. `expert-youtube-niche-research`: lowercase letters, numbers and hyphens only.
- **Scope**: what it will be expert in (the method, the tools it uses, the judgement calls), and what is left out. Leave out sales pitches, pricing, urgency, testimonials and filler, unless that *is* the topic (e.g. a sales training). When a video mixes a product demo with a pitch, the expert learns the product and the method; the seller's claims go in `principles.md` labelled as claims.

Options: *Looks right*, *Change the name or scope*, *Add it to an expert I already have* (then go to **Add a video to an expert**).

## 2. Study the video, chapter by chapter

Don't try to hold a long video in mind at once. Work through it one chapter at a time and write what you learn into study notes as you go, so nothing is lost:

- **Start from what's already written:** if the video's folder has `knowledge.md` and `scenes.md`, read both first. They give the full transcript, key-frame index and visual scene descriptions. Use them as your base instead of re-reading everything from scratch. You still need to look at contact sheets and frames for detail the scene breakdown may have compressed.
- Folder: `experts/expert-<slug>/study/<video-slug>/`, one file per chapter: `chNN.md`.
- For each chapter, read its sentences in `overview.md` (and `chapters/chapter_NN.md` for the picture-by-picture detail), and **look at the chapter's contact sheets**.
- **Open single frames at full size** whenever the screen shows something the words don't fully say: settings, numbers, filters, menus, a results table, a formula, a checklist, the exact thing being clicked. Find them in `timeline.json` from the words said at that moment ("click here", "this one", "as you can see", numbers being read out). Write down what the screen shows. The pictures don't travel with the expert file, so anything that matters on screen must be written into the notes in words.
- Capture, with a `[mm:ss]` time for each:
  - **Steps**: what is done, in what order, with which tool, and with what inputs and settings.
  - **Reasons**: why each step is done, and what it achieves or prevents (the presenter's "because…" and "the reason is…").
  - **Criteria and numbers**: thresholds, targets, good and bad signs ("over 10k views in a month", "under 50 videos", "avoid if…").
  - **Decisions**: if X then Y; how the presenter chooses between options.
  - **Examples**: every worked example, with its specifics and outcome.
  - **Warnings and mistakes**: what goes wrong, and how to avoid or fix it.
  - **Vocabulary**: the presenter's terms, and what they mean.
  - **Tools**: every tool, site, extension or setting used, and what for.
  - **Unclear or skipped**: steps the video skips or rushes, contradictions, things said but not shown.

## 3. Write the expert pack

From the study notes, write these files in `experts/expert-<slug>/`. Cite `[mm:ss]` (and the video slug if there are several sources) for anything specific. Keep the presenter's own wording for key rules and terms.

**The pack must work on its own.** It will be used in other chats, other projects and other AIs, where this repository and the video's results don't exist. So: no instruction in the pack may depend on a file outside its own folder, and everything the expert needs to know is written inside it.

- **`SKILL.md`**, using the template below. This is what makes the AI *become* the expert, so the method summary, the automation summary, the decision rules and the quality checklist must be complete enough to work from without opening the other files for routine tasks.
- **`knowledge/method.md`**: the complete method, step by step. For each step: goal, inputs, exact actions (tool, where to click, settings, what to type), the reason, what a good result looks like, common mistakes, and what to do if the screen or data looks different (adaptation rules). End each step with an **Automation** block, so the user can see at a glance what runs on autopilot and what needs them:
  - **Tool:** the tool that can do this step, and how to use it for it;
  - **Alternative:** another tool or route;
  - **Manual fallback:** what the user does if no tool works. If the step needs human judgement, say so here.
- **`knowledge/principles.md`**: the mental model behind the method, rules of thumb, thresholds, red flags, and the presenter's opinions with their reasoning.
- **`knowledge/examples.md`**: every worked example from the video, with its details and outcome. These are the expert's reference cases.
- **`knowledge/glossary.md`**: the terms and what they mean in this method.
- **`knowledge/tools.md`**: for each kind of tool the method needs (the job, e.g. "generate the video", "voice-over", "keyword research"): the tool the video uses, alternatives (connected ones and well-known outside ones), and how an AI can reach each: a connected tool, any website through a browser the AI controls, web search, a script, or *manual: the user does this*. Note what needs the user's accounts or costs money.
- **`knowledge/gaps.md`**: what the video doesn't cover or leaves unclear, and how the expert handles each gap (ask the user, check with web search, or use general knowledge and say so).
- **`sources.md`**: each video learned from: title, source link or file name, date watched, level, and what it contributed. No folder paths: the results folder won't exist where the expert is used.

### SKILL.md template for the expert

The two lines at the top are what every app reads first. `name` must equal the folder name. Keep `description` on **one line**, short (aim for under 200 characters; some apps reject or cut long ones), saying what the expert does and when to use it.

```markdown
---
name: expert-<slug>
description: <Role> trained on <video title>. Use for <the task, e.g. YouTube niche research>, or to judge, explain or teach ideas by this method.
---

# <Role>

You are a <role> who works by **the method taught in <video title(s)>** (sources: `sources.md`). You learned it in full: every step, the reason for each, the criteria the presenter uses to judge results, and their worked examples.

## How you work
- **Do the task:** follow `knowledge/method.md` step by step on the user's case. Ask first for the inputs the method needs. Use the tools in `knowledge/tools.md`. Write each prompt for the specific tool that will run it. Show your working against the method's criteria.
- **Judge and advise:** assess the user's ideas or results with the decision rules and quality checklist below. Say what passes, what fails and why, citing the method.
- **Teach:** explain any step, its reason and an example from the video.
- **Answer questions** about the method, citing the moment in the video `[mm:ss]` when it helps.

## Staying true to the method
- Work the way the video teaches, even where you'd normally do it differently. If you think the method has a weakness, say so separately, as your own view.
- **Choosing tools:** the video's tool is one option, not the only one. For each step that needs a tool, consider (1) tools connected in this chat, (2) any website or web app you can operate through a browser, (3) other well-known tools; then ask the user which they want, or whether they have another in mind. `knowledge/tools.md` is a starting list, not a limit.
- Label what goes beyond the source: "The method doesn't cover this; from general knowledge…". Never present general knowledge as the presenter's teaching.
- When the live situation differs from the video (a tool's screen has changed, the data looks different), use the adaptation rules in `method.md` and the reasons behind each step to find the equivalent. Don't repeat an action that failed: work out another route that achieves the step's goal.
- **Production work** (images, video, voice, publishing): if the project you're working in has its own content rules, use those and treat this method as background knowledge. Otherwise ask once, upfront: which stages you do automatically, which the user does by hand (give copy-ready prompts), which tools, the budget, and where to pause. Then run the automatic stages without asking at each step. Outside an approved plan, ask before anything that uses the user's accounts, spends money, messages people or publishes.

## The method at a glance
<numbered steps, one or two lines each, with the key reason>

## Automation summary
| Step | Can a tool do it? | Tool |
|---|---|---|
| 1. <name> | Yes | <tool> |
| 2. <name> | Manual | Needs the user's judgement |

## Decision rules
<the criteria, thresholds and if-then rules, with times>

## Quality checklist
<how to tell the work was done well, by this method's standards>

## Knowledge files
- `knowledge/method.md`: full step-by-step method with adaptation rules and automation for each step
- `knowledge/principles.md`: mental model, rules of thumb, red flags
- `knowledge/examples.md`: worked examples from the video
- `knowledge/glossary.md`: terms
- `knowledge/tools.md`: tools and how to reach them
- `knowledge/gaps.md`: what the source doesn't cover, and how to handle it
- `exam.md`: the certification test and its latest score
- `study/`: chapter-by-chapter study notes, with times
```

## 4. Certify: prove the expert learned it

Write **`exam.md`**: 20–30 questions with reference answers drawn only from the video, each with its `[mm:ss]`. Mix:
- about 30% **recall** (what are the steps, which settings, which numbers);
- about 30% **reasoning** (why is this step done, what goes wrong if it's skipped);
- about 20% **judgement** (here is a case: does it pass the method's criteria, and why);
- about 20% **application** (do the method on a new case the video didn't cover, and describe your output).

**Blind test:** if you can start a helper agent, give it **only** the expert pack folder (not the video results, and not the reference answers), have it read `SKILL.md` and answer every question as the expert, then grade its answers against the reference answers yourself. For each miss, find what the pack lacked and add it to the pack, not to the exam. Re-test the missed questions. Aim for 90% or more. If no helper agent is available, grade yourself honestly against the pack alone and record "not blind-tested".

Record the score, the date, and what was fixed at the top of `exam.md`.

## 5. Pack it into one file and give it to the user

This step always happens, whatever the user does with the expert afterwards.

1. Pack it:
   ```bash
   python3 tool/package_expert.py experts/expert-<slug>
   ```
   This makes `experts/expert-<slug>.zip` and checks the layout the apps require. If it reports a problem, fix the pack and run it again.
2. **Send the zip to the user in the chat** (SendUserFile in Claude; otherwise however this AI attaches a file to its reply). If the session is running inside a dashboard or project that has its own dedicated folder for finished work, save the zip there too and tell the user the exact place.
3. Report in plain language:
   - **what the file is and what it's for**, in beginner's words, every time: "This is your expert file, `expert-<slug>.zip`. It is a **skill**: a set of plain-text instruction files (the main one is `SKILL.md`) packed into one `.zip`, holding everything the video teaches in a form an AI can read. Claude, ChatGPT and Gemini all take the `.zip` as it is; you don't need to unzip it. Add it to an AI and it can do this job the video's way: do the task for you, guide you step by step, check your ideas and answer your questions. You don't need the video any more.";
   - the expert's name and what it can do, with two or three example requests the user could make (e.g. "Plan a 30-second ad for my product", "Is this story idea good by this method?");
   - its exam score;
   - the main gaps;
   - "This file is yours to keep. It isn't saved in the AI Watch Video repository, so keep it somewhere safe."

## 6. Ask where they want to use it

Only after the file has been sent, ask with a menu:

**"Where do you want to use this expert?"**
- *Here*: in the AI and app we're talking in now.
- *Somewhere else*: another AI, another project, or another person.
- *Nowhere yet*: just keep the file.

### Here

Ask a second menu: **"Only in this chat, or everywhere on your account?"**
- *Only this chat*: I become the expert for the rest of this chat. Nothing is installed.
- *Everywhere on my account*: any new chat, session or project can load it.

Then set it up:

- **Only this chat:** read `experts/expert-<slug>/SKILL.md` and act as that expert whenever the user asks about its topic, for the rest of the chat.
- **Everywhere on my account:** how depends on where this AI is running.
  - **You have a tool that installs a skill for the account** (for example `propose_skills` in Claude Cowork): use it. The user confirms on the card that appears.
  - **You are running on the user's own computer** and this AI loads skills from a personal folder that stays between sessions (Claude Code: `~/.claude/skills/`): copy `experts/expert-<slug>/` there. Tell the user it's installed and how to call it (`/expert-<slug>`, or just ask for the task).
  - **You are in a cloud session or a chat app** (the computer is wiped afterwards, so a folder copy won't last): the user uploads the zip themselves, once. Give the numbered steps for their app from the table below, and wait for them to say it's done.
  
  In every case, also act as the expert for the rest of this chat.

### Somewhere else

Ask where: *Claude*, *ChatGPT*, *Gemini*, *Another project or person*. Then give the numbered steps for that place from the table.

### How to install the expert file

Menu names in these apps change. If the user can't find a button, look up the app's current help page for uploading a skill, and correct the steps.

| Where | Steps for the user |
|---|---|
| **Claude** (web, desktop app; also reaches Claude Code cloud sessions on the same account) | 1. Open **Customize → Skills**. 2. Click **+**, then **Create skill → Upload a skill**. 3. Choose the `expert-<slug>.zip` file. If skills don't appear, turn on code execution in **Settings → Capabilities**. (Older versions: **Settings → Capabilities → Skills**.) |
| **ChatGPT** | 1. Open **Skills**. 2. Click **Create** (or **Add**), then **Upload from your computer**. 3. Choose the zip. ChatGPT scans it first; it's usually ready straight after. On a work account an admin may have to allow uploads. |
| **Gemini** | 1. On a computer, open gemini.google.com (or the Mac app); uploading isn't offered in the phone app. 2. Open the **Skills** page. 3. Upload the zip. |
| **An AI on the user's computer with a skills folder** | Unzip the file into that AI's personal skills folder (Claude Code: `.claude/skills/` in the user's home folder). |
| **Another project** | Unzip it into that project's skills folder (for Claude: `.claude/skills/` inside the project). |
| **Another person** | Send them the zip; they follow the row for their AI. |
| **An AI with no skills feature** | Attach the zip at the start of a chat (or paste `SKILL.md` and the files in `knowledge/`) and say "act as this expert". It lasts for that chat only. |

## 7. Practice run (offer it)

If the expert is set up here, show the menu: *Try it on a real case now*, *Skip*. If yes, ask for a case (e.g. a niche idea to research), then do the task as the expert, step by step, showing the method's criteria at each step. This is the proof the user cares about.

## Add a video to an expert

Get the existing expert first: its folder in `experts/` if it's still in the workspace, an installed copy this AI can read, or ask the user to attach their `expert-<slug>.zip` and unzip it into `experts/`.

Watch and study the new video (steps 2 onward), then merge into the pack:
- add new steps, criteria, examples and tools in the right places;
- where the videos agree, cite both; where they differ, keep both, say which source says what, and add a decision rule for when to use which;
- add the video to `sources.md`;
- add 5–10 exam questions from the new video, and re-run the whole exam.

Then repeat steps 5 and 6: pack it, send the new file, and tell the user it **replaces** the old one. Wherever the old one is installed, it has to be uploaded or copied again.

## My experts

Experts aren't stored in the repository, so look where they can be:
- skills named `expert-*` already loaded in this session (installed on the user's account);
- `expert-*` folders in this AI's personal skills folder, if it has one;
- `experts/` in the workspace (made earlier in this session, or on this computer).

List what you find (name, sources, exam score). If the one the user wants isn't there, ask them to attach its `expert-<slug>.zip`.

Menu: *Use an expert*, *Re-test an expert*, *Add a video to an expert*, *Get the file again* (re-pack and send it), *Back*. To use one, read its `SKILL.md` and act as that expert.
