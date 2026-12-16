# Agent report

Sci-Fi Atlas, 16 December 2026. Figures are marked (m) measured or (e) estimated.

| Agent | Model | Tasks done / failed / retried | Output | Time | Tokens in | Tokens out | Total tokens | Cost | Extra paid | Contribution |
|---|---|---|---|---|---|---|---|---|---|---|
| Claude | Claude Opus 5.5 | 7 / 0 / 0 | 1,149 lines; 61 films re-sorted; all 500 placements checked; 81 short texts | 53 min (e) | 16,827,997 (m) | 134,457 (m) | 16,962,454 (m) | $8.69 (e) | $0.00 (e) | 45% |
| Antigravity | Gemini 4 Hydrogen (High) | 1 / 0 / 0 | 3,948 lines in 10 files | 7 min (m) | 2,056,855 (m) | 90,376 (m) | 2,147,231 (m) | $1.29 (e) | $0.00 (e) | 19% |
| Codex | gpt-6-luna | 2 / 1 / 1 | 2,093 lines in 18 files; 8 review findings | 38 min (m) | 7,606,838 (m) | 116,660 (m) | 7,723,498 (m) | $0.16 (e) | $0.00 (m) | 20% |
| DeepSeek | deepseek-flash | 1 / 0 / 0 | 3,892 lines in 6 files | 9 min (m) | 3,863,167 (m) | 135,145 (m) | 3,998,312 (m) | $0.10 (e) | $0.10 (e) | 13% |
| Ollama | qwen3:8b (local) | 1 / 0 / 0 | 93 keywords, 10 draft definitions | 40 min (m) | 2,303 (m) | 3,022 (m) | 5,325 (m) | $0.00 (m) | $0.00 (m) | 3% |
| Total |  | 12 / 1 / 1 | 11,082 lines | 2 h 26 min (e) | 30,357,160 (m) | 479,660 (m) | 30,836,820 (m) | $10.24 (e) | $0.10 (e) | 100% |

## Quality

- **Claude:** Not applicable: lead and reviewer.
- **Antigravity:** 7 of 10 files unchanged (70%). Fixed: hero and film backdrops out of place, Neo-Kyoto film page covered by a border, phone layout, compare columns, wordy copy.
- **Codex:** First attempt rejected as about 10% complete. Second: 12 of 18 files unchanged (67%). Fixed: title sorting, notes lost after a data refresh, a misaligned table column. Review: 3 of 8 findings accepted.
- **DeepSeek:** 5 of 6 files unchanged (83%). Fixed: one tolerance Claude had specified wrongly, one false alarm.
- **Ollama:** 0 of 1 file unchanged. 93 of the 183 final keywords came from its draft; every exclusion it wrote was removed.

## Time

- Start to finish: 1 h 60 min (e)
- All agents added together: 2 h 26 min (e)
- Waiting for approval, included in start to finish: 5 min (e)

## How the contribution was worked out

| Task | Weight | Claude | Antigravity | Codex | DeepSeek | Ollama |
|---|---|---|---|---|---|---|
| Schema, ownership, design direction | 8 | 8 | 0 | 0 | 0 | 0 |
| Data scripts | 14 | 1 | 0 | 0 | 13 | 0 |
| Subgenre rules | 8 | 5 | 0 | 0 | 0 | 3 |
| Run data, check placements | 5 | 5 | 0 | 0 | 0 | 0 |
| HTML, CSS, five themes | 22 | 3 | 19 | 0 | 0 | 0 |
| JavaScript features | 20 | 2 | 0 | 18 | 0 | 0 |
| Introductions and takes | 7 | 7 | 0 | 0 | 0 | 0 |
| Site review | 4 | 2 | 0 | 2 | 0 | 0 |
| Integration and fixes | 5 | 5 | 0 | 0 | 0 | 0 |
| Testing | 4 | 4 | 0 | 0 | 0 | 0 |
| README, report, GitHub | 3 | 3 | 0 | 0 | 0 | 0 |
| **Total** | **100** | **45** | **19** | **20** | **13** | **3** |

## Share of the final code

Lines of HTML, CSS, JavaScript and Python, including tests. Line counts are measured; the part Claude changed is estimated.

| Agent | Lines | Share |
|---|---|---|
| Claude | 1,149 | 10.4% |
| Antigravity | 3,948 | 35.6% |
| Codex | 2,093 | 18.9% |
| DeepSeek | 3,892 | 35.1% |
| Ollama | 0 | 0.0% |

## Prices used

USD per million tokens, checked on 16 December 2026.

| Model | Input | Cached input | Output | Source |
|---|---|---|---|---|
| Claude Opus 5.5 | $4.00 ($8.00 to write a 1-hour cache) | $0.20 | $20.00 | [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) |
| Claude Haiku 5.5 (web reading) | $0.10 ($0.125 to write cache) | $0.01 | $0.50 | [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) |
| gpt-6-luna | $0.10 | $0.01 | $0.50 | [OpenAI](https://developers.openai.com/api/docs/pricing) |
| Gemini 4 Hydrogen | $1.50 | $0.075 | $7.50 | [Google](https://aistudio.google.com/docs/pricing) |
| deepseek-flash, off-peak | $0.15 | $0.003 | $0.60 | [DeepSeek](https://api-docs.deepseek.com/quick_start/pricing) |

## Notes

- Tasks are shown as done / failed / retried. Codex's first JavaScript attempt was rejected and redone.
- Share of the project: each task had a weight, all adding up to 100. The weight was split between the agents whose work survived in the finished site. The split is a judgement by Claude, which is also one of the agents.
- Claude's share is higher than first planned (45% instead of 32%), because fixes to other agents' work count towards Claude.
- The Settings panel with 20 print fonts was requested after the weights were set, so it isn't part of the percentages. Claude built it. Its time, tokens and lines are included.
- Input tokens include text re-read from cache: Claude 16,356,201, Antigravity 1,733,235, Codex 7,357,258, DeepSeek 3,816,320. Cached text costs much less.
- Costs are measured tokens multiplied by official API prices on 16 December 2026. They are estimates of what the work would cost through the API.
- Extra is what was probably paid on top of subscriptions. Claude and Antigravity are assumed to be covered by a plan; Codex ran on a ChatGPT sign-in; DeepSeek is assumed to be billed by use; Ollama ran on this PC.
- The four workers were meant to run at the same time, but DeepSeek, Antigravity and Codex ended up running one after another. Ollama's draft and the data download ran alongside them.
- Claude's time covers its logged work phases. Ollama's connection test is not counted.
- TMDB's terms restrict using its content with AI, so no film data was sent to the four workers. Ollama wrote its rules from general knowledge, and a plain script applied them.
