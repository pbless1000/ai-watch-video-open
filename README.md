# AI Watch Video

Lets Claude **watch and understand a whole video**. Its signature feature is
**word-to-frame alignment**: every spoken word is matched to the exact picture
on screen when it was said, and to its sentence, shot and chapter.

Free and open source ([MIT licence](LICENSE)). It was built with Claude by someone who isn't a developer, for people who aren't developers either. The menus and guides are in plain language.

## Use it

- **In Claude:** start a Claude Code session on this repository (`bash tool/setup.sh`
  installs what it needs), type `/ai-watch-video`, and follow the menu. You can upload a
  video or paste a link, say what you want to end up with (expert knowledge, a
  recreation, or notes only) and pick a detail level. You are handed the finished
  files in the chat; nothing made from a video is saved in this repository.
- **On your own computer:** download this repository (Code → Download ZIP), open
  **For Mac** or **For Windows**, and double-click the guide page there. Install once,
  then double-click **Start AI Watch Video**. Full guide: [docs/LOCAL-PC-GUIDE.md](docs/LOCAL-PC-GUIDE.md).

## Detail levels

You choose one per video, and can also focus on just part of a video.
Measured accuracy and speed are in
[benchmarks/test-videos/LEVELS-BENCHMARK.md](benchmarks/test-videos/LEVELS-BENCHMARK.md).

| Level | What it matches |
|---|---|
| **Scene** | Each shot's key pictures ↔ what is said in it. Fastest, least precise. |
| **Sentence** | Pictures ↔ whole sentences |
| **Word** | Word-to-frame alignment: each word ↔ the exact picture on screen. Recommended. |
| **Frame** | Every video frame checked, larger speech model. Slowest, catches even 2-frame flashes. |

## What's here

| Folder | What's in it |
|---|---|
| `For Mac/`, `For Windows/` | Installers, the Start file and an install guide page for each kind of computer |
| `tool/` | The program itself (`ai_watch_video.py`), the PC menu, the cloud setup script, the expert packer |
| `docs/` | Guides: how to install on your own computer, video source options, blocked-link workarounds |
| `.claude/skills/ai-watch-video/` | The `/ai-watch-video` menu for Claude |
| `watched/` | Working folder for a video's analysis while it is being used. Not saved to GitHub: on your own computer it stays on that computer; in the cloud it lasts for the session |
| `experts/` | Working folder where an expert is built before it is packed into one `expert-<name>.zip` and handed to you. Not saved to GitHub |
| `benchmarks/` | Small synthetic test videos with known right answers, the scorers and the level benchmark |

## Re-check the numbers any time

```bash
python3 benchmarks/test-videos/benchmark_levels.py --speed-video <a 60-second clip>
```

## Good to know

- The accuracy numbers come from short synthetic test videos. Real videos vary, so run the benchmark yourself and check important details.
- The installers were written and checked on a cloud computer. If one stumbles on your PC or Mac, please open an issue with the message you saw.
- Only download videos you have the right to use, and follow each site's rules. You are responsible for what you make with the results.
- Contributions are welcome: open an issue or a pull request.

## Licence

[MIT](LICENSE). The packages and speech models the installers download have their own licences.
