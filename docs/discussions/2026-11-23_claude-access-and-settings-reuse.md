# 2026-11-23: How users connect Claude, settings re-upload, and the "rates" question

## Questions and answers
1. **Who pays for AI?** User: "We need MCP or API key support, so users connect their own Claude CLI or Claude API
   and are billed by Claude itself."
2. **Settings file re-upload in v1?** User: yes.
3. **Totals only, or also rates?** User: not clear. Re-explained below; answer pending.

## Decisions
- AI access: (a) user's own Anthropic API key in the web app, (b) the engine as an MCP server for Claude Code CLI,
  Claude Desktop and claude.ai connectors, (c) no-AI lists mode. The app owner pays nothing for AI.
- Settings file re-upload with a column mismatch check is in v1.

## Options considered for AI access
| Option | Billing | Trade-off |
|---|---|---|
| App owner's key + daily limit | App owner | Rejected by user |
| User's API key | User, via Anthropic Console | Needs safe key handling |
| MCP server | User, via their Claude plan / API | Users need Claude Code / Desktop / claude.ai; best privacy in local mode |
| Claude subscription login inside our web app | — | Not a supported path for third-party apps as far as we know; not used |

## Beginner explanation
1. The app has a "thinking helper" (Claude) for understanding questions and writing findings.
2. Instead of us paying for it, each user plugs in their own Claude, like plugging your own SIM card into a phone:
   you pay your own operator.
3. Two plugs: paste your Claude key into the app, or connect the app to the Claude you already use (Claude Code
   or the Claude app) as a tool.
4. Without any Claude, the app still works with lists.

## Technical explanation
- API key: backend calls the Messages API with the user's key; key held encrypted in memory for the session only.
- MCP: engine wrapped as an MCP server (stdio locally, Streamable HTTP remotely); tools return summaries and logs.
- The engine stays deterministic; Claude only maps intent to settings and writes text.

## Next steps
1. User answers the totals-vs-rates question.
2. Approve the design doc, then write the implementation plan.

## Follow-up: question 1 re-explained (user still unclear)
Re-explained with a school-marks example: an average can fall when no class got worse, only because more
students are in the weaker class. Proposed default: the app handles this properly (option b) unless the user objects.
