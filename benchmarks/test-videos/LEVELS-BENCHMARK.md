# AI Watch Video levels: measured accuracy and speed

Measured on the test videos with known right answers (`test-videos/`).
Accuracy score = average of the four percentages.

| Level | Accuracy score | Words → right picture | Words timed within 0.1 s | Quick moments caught | Shot changes found | Processing time per minute of video |
|---|---|---|---|---|---|---|
| **scene** | **54/100** | 62% | 12% | 40% | 100% | 20 s |
| **sentence** | **67/100** | 75% | 12% | 80% | 100% | 29 s |
| **word** | **89/100** | 100% | 75% | 80% | 100% | 45 s |
| **frame** | **94/100** | 100% | 75% | 100% | 100% | 116 s |

- **scene**: each shot's key pictures matched to what is said in it (fastest)
- **sentence**: pictures matched to whole sentences
- **word**: word-to-frame alignment: every word matched to the exact picture on screen
- **frame**: every video frame checked, larger speech model (slowest, most detailed)

What the tests contain: 8 colour words said as a box changes colour (timing test); a hand and a small object moving and vanishing on a grainy scene, plus a 2-frame flash (hand test); 3 cuts, a dissolve and a camera pan (shot test). Speed measured on a 60-second 720p clip.
