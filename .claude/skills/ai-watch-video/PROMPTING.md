# Prompting: write every prompt for the tool that will run it

**Quality is mostly in the prompt.** A prompt that works well on one tool can fail on another, because the models underneath differ in what they understand. Never reuse one prompt across tools. Once the user has chosen a tool for a stage (`CHOOSING-TOOLS.md`), write that stage's prompts **specifically for that tool**: its model's strengths and weaknesses, its input fields, limits and syntax.

## Before writing prompts for a tool
0. **Load the tool's own skill first**, if the user has one (`MY-TOOLS.md` → *Tool skills*). It takes precedence over the notes below.
1. Read its notes below, and the user's notes on it in `MY-TOOLS.md`.
2. Read the tool's own log in `prompt-log/` (what worked and what didn't for this user).
3. If the notes are missing or more than about 3 months old, check the tool's **current official prompting guide** (web search) and update the notes below. Models change often.
4. Check the tool's fields: is there a separate negative prompt, start/end frame, reference images, camera presets, a duration setting, or a voice/emotion selector? Put each instruction in the field built for it, not all in one text box.

## Principles for every tool
- **Write the way the model reads:** subject → action → setting → lighting and mood → camera → style, plus audio if the tool makes sound.
- **Consistency anchors:** for a recurring character, write one fixed description block (face and build, hair, wardrobe, distinctive marks) and paste it **word for word** into every prompt where they appear. Use the tool's reference-image or consistent-character feature whenever it has one. Do the same for recurring locations and products.
- **One clip, one main action.** Split complex beats into several shots.
- **Camera:** name one clear move (static, slow push-in, pan left, tracking shot, orbit), and say how it ends ("then settles").
- **Image-to-video:** describe **only the motion**, camera and sound. The image already holds the look; re-describing it causes drift.
- **Weaker or older models need more help, not less:**
  - shorter clips, one subject and one simple action;
  - plain, concrete words, avoiding metaphors and abstract moods ("tense" → "she grips the table, jaw tight");
  - the full character anchor repeated every time;
  - start from a strong still image (made with the best image tool available) and use image-to-video, with first and last frames where offered;
  - avoid on-screen text, hands doing fine tasks, crowds, fast action and several people interacting;
  - build length in the editor from many short clips, rather than asking one generation for a long scene;
  - do dialogue with a separate voice track plus a lip-sync feature, rather than generated speech.
- **Stronger models** (e.g. Google Veo) can take richer prompts: cinematography, layered action, audio and dialogue in one prompt, but still one clear idea per clip.
- **Test before batching:** run 2–3 short variants of the first prompt, pick the best, and apply what you learned to the rest of the batch.
- **Log what you learn:** after each job, add a few lines to `prompt-log/<tool>.md` (what worked, what failed, settings), so the next prompts start better.
- **For manual stages** (the user generates), deliver copy-ready blocks: numbered in shot order, each with the tool's field names (*Prompt:*, *Negative prompt:*, *Start frame:*, *Duration:*…), and which file or image to attach.

## Tool notes (check freshness; add tools as the user uses them)

### Google Veo (via Flow, Gemini or AI Studio): strong model, generates video *with* sound
- Write like a director: shot and camera (lens, movement) → subject → action → setting and lighting → style → **audio**: ambient sound, sound effects, music, and dialogue written as `Character says: "…"` with how they say it.
- Clips are short (about 8 s); chain them with Flow's extend/scene tools. For consistent characters, use reference images ("ingredients") or start frames.
- Rich prompts work well (roughly 100–150 words). Negative prompts are supported. Iterate in Flow with plain-language changes. *Checked 2026-10-07 from secondary guides; confirm with Google's official guide.*

### Kling: strong motion, 5–10 s clips
- Text-to-video: subject + motion + scene + camera + lighting/atmosphere. Image-to-video: **motion only**.
- Name the camera move and its end point. Keep camera and subject motion distinct ("camera pushes in while she turns her head").
- Use the **negative prompt** field for flicker, distortion, morphing, extra limbs or an inconsistent face. Calm aggressive motion with words like "slow" and "subtle". Prompt length depends on the model version; newer versions take more elements. *Checked 2026-10-07.*

### Runway, Sora and similar strong video models
- The same structure as Veo. Use their reference and character features for consistency. Image-to-video: describe motion only.

### VideoExpress AI: the model isn't named; treat it as mid-tier until tested
- Clips are **5 s (Basic) or 10 s (All-Access)**, so plan one beat per clip and assemble in its timeline editor.
- Apply the "weaker models" rules strictly. Start from strong stills (Artistly or another image tool) and use **image-to-video with first and last frames** to control where the shot begins and ends. Camera moves are set by prompt wording: one simple move per clip ("slow zoom in", "pan right").
- For talking scenes, use **AI actors / lip-sync with a CloneVoice or uploaded voice track** instead of hoping the model speaks.
- Its **AI Prompt Writer** can expand ideas, but review its output against these rules; don't send it unchecked.
- Fix problems with its inpainting or object removal, rather than regenerating whole clips. Keep a per-tool log: its real behaviour beats these assumptions.

### Artistly AI: images and consistent characters
- Use its **consistent character** tools to make the character sheet first, then the scenes. Put the character anchor block in every prompt.
- Specify style (from its ~50 styles), colour, background and resolution in its own controls, not in the prompt text. It's good at clean text in images (thumbnails, covers).

### TalkingPhotos AI: photo → talking/singing/dancing
- The quality comes from the **input photo** (front-facing, well lit, mouth visible, neutral expression, high resolution) and the **audio**. Prompt the photo for that if you generate it.
- Use CloneVoice audio for the best voice; keep lines short and natural; pick actions from its list rather than describing them.

### CloneVoice AI: voice, music, sound effects
- Pick or design the voice that already suits the delivery (**AI Prompt to Voice**: describe age, accent, tone, pace, character).
- Add emotions and sound effects (laugh, sigh, pause) the way the app provides; write pauses with punctuation (commas, ellipses, line breaks). Spell out numbers and hard names the way they should sound.
- Preview a **full paragraph**, not just a short clip: the full script can sound different from the preview. Generate in sections so one bad take doesn't mean redoing everything (the voice can't be swapped after generating).

### ElevenLabs (v3)
- The chosen voice matters most. Direct the delivery with audio tags such as `[whispers]`, `[laughs]`, `[sighs]`, `[excited]`. No SSML breaks: use ellipses or dashes for pauses, and CAPS for emphasis. Use few tags, and never contradictory ones. Inputs over ~250 characters are steadier; generate a few takes. *Checked 2026-10-07; check the current model.*

