# Agent report

Sci-Fi Atlas, 16 December 2026. Figures are marked (m) measured or (e) estimated.

| Agent | Model | Tasks done / failed / retried | Output | Time | Tokens in | Tokens out | Total tokens | Cost | Extra paid | Contribution |
|---|---|---|---|---|---|---|---|---|---|---|
| Claude | Claude Opus 5.5 | 10 / 0 / 0 | 1,559 lines; 204 films re-sorted by hand; 104 short texts | 1 h 25 min (e) | 31,798,370 (m) | 202,168 (m) | 32,000,538 (m) | $13.91 (e) | $0.00 (e) | 41% |
| Antigravity | Gemini 4 Hydrogen (High) | 2 / 0 / 0 | 4,644 lines in 10 files | 11 min (m) | 3,557,694 (m) | 139,538 (m) | 3,697,232 (m) | $2.01 (e) | $0.00 (e) | 20% |
| Codex | gpt-6-luna | 3 / 1 / 1 | 2,295 lines in 19 files; 8 review findings | 44 min (m) | 8,652,814 (m) | 135,484 (m) | 8,788,298 (m) | $0.18 (e) | $0.00 (m) | 21% |
| DeepSeek | deepseek-flash | 2 / 0 / 0 | 4,418 lines in 6 files | 12 min (m) | 5,613,723 (m) | 179,412 (m) | 5,793,135 (m) | $0.14 (e) | $0.14 (e) | 16% |
| Ollama | qwen3:8b (local) | 1 / 0 / 0 | 93 keywords, 10 draft definitions | 40 min (m) | 2,303 (m) | 3,022 (m) | 5,325 (m) | $0.00 (m) | $0.00 (m) | 2% |
| Total |  | 18 / 1 / 1 | 12,916 lines | 3 h 12 min (e) | 49,624,904 (m) | 659,624 (m) | 50,284,528 (m) | $16.24 (e) | $0.14 (e) | 100% |

## Quality

- **Claude:** Not applicable: lead and reviewer.
- **Antigravity:** 7 of 10 files unchanged (70%). Fixed: hero and film backdrops out of place, Neo-Kyoto film page covered by a border, phone layout, compare columns, wordy copy. In the update, only the phone rank numbers needed a fix.
- **Codex:** First attempt rejected as about 10% complete. Second: 12 of 18 files unchanged (67%). Fixed: title sorting, notes lost after a data refresh, a misaligned table column. Review: 3 of 8 findings accepted. In the update, only scrolling between pages needed a fix.
- **DeepSeek:** 5 of 6 files unchanged (83%). Fixed: one tolerance Claude had specified wrongly, one false alarm. Its update was accepted unchanged.
- **Ollama:** 0 of 1 file unchanged. 93 of the 183 final keywords came from its draft; every exclusion it wrote was removed.

## Time

- Start to finish: 2 h 32 min (e)
- All agents added together: 3 h 12 min (e)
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
| Update: 1,100-film data | 8 | 0 | 0 | 0 | 8 | 0 |
| Update: Rankings design | 8 | 1 | 7 | 0 | 0 | 0 |
| Update: Rankings JavaScript | 8 | 1 | 0 | 7 | 0 | 0 |
| Update: spec, placements, testing | 6 | 6 | 0 | 0 | 0 | 0 |
| **Total** | **130** | **53** | **26** | **27** | **21** | **3** |
| **Share** | **100%** | **41%** | **20%** | **21%** | **16%** | **2%** |

## Share of the final code

Lines of HTML, CSS, JavaScript and Python, including tests. Line counts are measured; the part Claude changed is estimated.

| Agent | Lines | Share |
|---|---|---|
| Claude | 1,559 | 12.1% |
| Antigravity | 4,644 | 36.0% |
| Codex | 2,295 | 17.8% |
| DeepSeek | 4,418 | 34.2% |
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
- Share of the project: each task had a weight, set before the work began: 100 for the first build and 30 for the update to 1,100 films. The total is scaled to 100%. Each weight was split between the agents whose work survived in the finished site. The split is a judgement by Claude, which is also one of the agents.
- Claude's share is higher than first planned, because fixes to other agents' work count towards Claude.
- The font settings, phone search and Favorites were requested after the weights were set, so they aren't part of the percentages. Claude built them. Their time, tokens and lines are included.
- Input tokens include text re-read from cache: Claude 30,985,901, Antigravity 3,066,817, Codex 8,346,261, DeepSeek 5,486,080. Cached text costs much less.
- Costs are measured tokens multiplied by official API prices on 16 December 2026. They are estimates of what the work would cost through the API.
- Extra is what was probably paid on top of subscriptions. Claude and Antigravity are assumed to be covered by a plan; Codex ran on a ChatGPT sign-in; DeepSeek is assumed to be billed by use; Ollama ran on this PC.
- In the first build, DeepSeek, Antigravity and Codex ended up running one after another. In the update all three ran at the same time and finished in about six and a half minutes.
- Claude's time covers its logged work phases. Ollama's connection test is not counted.
- TMDB's terms restrict using its content with AI, so the four workers were told not to open the film data. Claude did read titles and tags to check the lists. Ollama wrote its rules from general knowledge, and a plain script applied them.
