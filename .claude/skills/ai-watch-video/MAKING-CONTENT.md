# Making content from a watched video (recreate, or produce with an expert)

Use this when the user wants to **recreate** a watched video, or have an expert **produce** something (images, videos, voice-overs and so on). Paths are relative to the ai-watch-video repository folder.

## 0. Whose method? The host project comes first

AI Watch Video may be called into a session, project or workspace that already has **its own frameworks** for creating or recreating content: for example custom instructions, hook and script frameworks, AI-influencer or real-influencer systems, or brand rules. Check before doing anything:

- the project's `CLAUDE.md` (or `AGENTS.md`) and any instructions in the session;
- the project's own skills (`.claude/skills/`, excluding AI Watch Video's own: `ai-watch-video` and `expert-*`);
- memory, context or knowledge folders (e.g. `memory/`, `context/`, `knowledge/`, `frameworks/`, `docs/`) and the session's project knowledge.

**If the host has its own content framework:**
- AI Watch Video's job is only to **watch, analyse and learn** the video. Then **hand over**: give the exact results folder (absolute path, e.g. `/home/user/ai-watch-video/watched/<slug>/`) and say that its `README.md` must be read first and the full analysis read from start to finish, as the README requires.
- Then **create or recreate using only the host project's frameworks, instructions and systems**: its hooks, script structure, influencer setup, tools and approval steps. Do **not** use the steps below (no 1:1-or-slight-changes menu, no AI Watch Video production steps), unless the user asks for them.
- The video's analysis is the **source material** fed into the host's framework, not a competing method.

**If the host has no such framework** (or this is the ai-watch-video repository itself): use the steps below.

**If it's unclear** whether something in the project is a content framework, ask once: *Use my project's framework*, *Use AI Watch Video's recreate steps*.

## 1. Recreate: 1:1 or with slight changes

First read the video's full analysis (its `README.md`, then everything it lists). If an expert pack exists for the topic, use it too.

**Open up the skeleton first (every recreation, host project or not).** A recreation is only as close as the measurements behind it:

1. `python3 tool/skeleton.py build <video> watched/<slug>` measures every cut to the frame and its kind (hard cut, jump cut, punch-in, dissolve, fade, flash), each shot's camera move, framing and colour look, every piece of on-screen text (time, place, size, colours, case; edit text vs. text printed on a product; captions vs. hook text; fine print), and the sound (loudness, music under the voice, tempo and beats, sound hits, voice-over vs. trending-sound lyrics, voice speed). Results: `watched/<slug>/skeleton/` (`SKELETON.md`, `skeleton.json`, shot sheets, text crops).
2. Look at every shot sheet and fill `skeleton/vision.json` for every shot (who, wardrobe, action, emotion, setting, product, camera angle, light, graphics, why it works) and the whole-video fields. `python3 tool/skeleton.py check watched/<slug>` must say COMPLETE before anything is planned.
3. `python3 tool/recreate.py plan watched/<slug> --changes changes.json --out <out>/blueprint.json` writes the shot-by-shot blueprint (exact frames, transitions, camera, framing, look, text style, sound hits) with the reference next to what changes. Write each shot's prompt for its tool (`PROMPTING.md`) with those facts in it.
4. When the parts exist: `recreate.py captions` (timed captions chunked like the reference), `recreate.py assemble` (cuts on the reference frames, transitions, camera moves on stills, colour matched per shot, text in the reference style and place, sound levels and hits), then `recreate.py compare watched/<slug> <video> --out <out>/match` for a match score out of 100 and a fix list. Fix and rebuild until it scores 90 or more, then watch the result fully.

A host project's own framework (section 0) still decides what changes and how; the skeleton, blueprint, assemble and match check are the measuring tools it uses.

**Making a new video in a style, not copying one video?** One video is not enough to learn a format. Tear down 5 to 10+ top videos of that format (`tool/teardown.py`), fill each `vision.json`, learn the profile (`tool/format.py learn`, then write its synthesis until `format.py check` passes), plan the new topic with `format.py plan`, and before delivery check the result with `format.py fit` (85 or more). To take a format into another niche, use `format.py bend`. Render with `tool/render.py`: storyboard stills first (check every still), then the full render, then the `loop` until it passes. Details: `tool/README.md`, *Learning a format* and *Rendering*.

Then ask:

- *Recreate it 1:1*: as close to the original as possible.
- *Recreate it with slight changes*: looks original, but stays close to what made the original work. Something that went viral once can go viral again.

For slight changes, **suggest** specific changes (any element can change: setting, characters, wording of the script, the hook, pacing, music, visual style, length, format…) with a line on why each keeps what worked. Then ask which to apply, and whether the user wants other changes too. **The user decides; nothing is changed without their choice.**

## 1b. Maximum creative effort
When making new content in a format (not a 1:1 recreation the user asked for), aim to beat the format's top creator, never to match a lower bar: a richer scene and lighting, more expressive characters, more movement and camera angles, tighter edit beats, more polish. Use our own characters, colours and fonts, never the competitor's unless the user says so. Check stills next to the leader's frames before the full render, and before delivery confirm every element matches or beats the leader. If a free tool limits quality, say so plainly and offer the tool that can do better. A host project's own rule for this comes first (section 0).

## 2. One upfront plan, then run without stopping

Ask these questions **once, together** (menus), before any production starts. Don't come back for permission at every step.

1. **Writing.** Scripts and prompts are always written by the AI, each prompt for the specific tool chosen for its stage (`PROMPTING.md`). So ask the tool question (3) before writing prompts. Ask: *Let the AI finish them* (the default) or *Show me the script and prompts to tweak and approve first*.
2. **Each production stage: automatic or manual?** List only the stages this job needs, e.g. images, image-to-video, video, voice-over / text-to-speech, music, editing, captions, publishing. For each stage:
   - **AI does it automatically**: with any tool, whether connected to Claude or not: a connected tool, or any website or web app the AI operates through Claude in Chrome, the built-in browser or computer use (e.g. Kling, Veo, ElevenLabs on their own sites);
   - **I'll do it manually**: the AI gives copy-ready prompts, one block per item, numbered in order, with settings, plus where each result should go.
3. **Tools for each stage.** Follow `CHOOSING-TOOLS.md`: for each stage, list (1) connected tools, (2) websites and web apps the AI can run through the browser, connected or not, and (3) other well-known tools. Then ask which the user wants, or whether they have another in mind. Each stage gets its own options.
4. **Cost and stopping points.** Show the estimated cost or credits for the automatic stages and ask for approval of that budget. Ask where (if anywhere) to pause for review, e.g. *after the script*, *after the images, before animating*, *only at the end*.

Before each stage's first use of a tool, load that tool's skill if the user has one (`MY-TOOLS.md` → *Tool skills*). Then **run all the automatic stages back to back without asking again**, within the approved plan and budget. Stop and ask only when:
- a pause point the user chose is reached;
- the next step would go over the approved budget, or spend money that wasn't in the plan;
- something new would be sent to people, published, or done in an account the plan didn't cover;
- a step fails twice by different routes, or a result clearly doesn't match the plan.

For manual stages, hand over the prompts at the right moment and continue with any automatic stages that don't depend on them. When the user says the manual items are done (and uploads or links them if needed), pick up from there.

Offer to **save these answers as the defaults** for next time (in the host project's own preferences, if it has a place for them; otherwise in `watched/<slug>/plan.md`, which lasts as long as the working folder does). Next time, show the saved plan and ask "Same as last time?".

## 3. Finish

- Include the match score and what could not be matched, if anything.
- Put the outputs in a sensible place (the dedicated results folder of the host project or dashboard, if it has one; otherwise `watched/<slug>/recreate/`) and **send the final files or links to the user in the chat**, saying where they were saved. Nothing is committed to the ai-watch-video repository: `watched/` is a working folder that git ignores.
- **Change check (recreations with slight changes):** a short checklist in chat confirming each approved change was made, e.g. "Setting: beach → mountains ✓". No report file.
