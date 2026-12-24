# AI Watch Video: rules for any AI working in this repository

These rules are for every AI that opens this repository (Claude, ChatGPT / Codex, Gemini, or another).

1. Read `CLAUDE.md` first. Its rules apply to you too, whatever AI you are.
2. The menu and the full workflow are in `.claude/skills/ai-watch-video/SKILL.md`. When the user wants a video watched, analysed, turned into expert knowledge or recreated, follow that file step by step.
3. Where the workflow names a Claude tool, use your own equivalent:
   - **AskUserQuestion** (a clickable menu): show the options as a short numbered list, each with its description, and wait for the user's choice.
   - **SendUserFile** (give the user a file): attach the file to your reply, or give a download link, however your app hands a file to the user.
   - **A helper agent** (for the expert's blind test): use one if you have it; if not, follow the fallback written in that step.
4. **Nothing made from a video is saved to this repository.** `watched/` and `experts/` are working folders that git ignores. Never commit or push a video's analysis, notes, recreation or expert. Hand the finished files to the user.
5. **An expert is one `.zip` file** in the skill format that Claude, ChatGPT and Gemini accept (`python3 tool/package_expert.py experts/expert-<name>`). Always send it to the user first. Then ask where they want to use it, and set it up the way they choose (`.claude/skills/ai-watch-video/BECOME-AN-EXPERT.md`, steps 5 and 6).
6. The user isn't a developer: plain language, one step at a time, and ask before anything that spends money, uses their accounts, messages people or publishes.
