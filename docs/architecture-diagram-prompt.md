# Architecture diagram prompt

Paste the block below into the image model.

```text
Draw a compact software architecture diagram for "ReviewPulse", an AI reputation copilot for cafés.

STYLE
- Landscape 16:9, white background, flat vector, rounded rectangles, thin borders, dark grey sans-serif text.
- Soft pastel fills: UI = light blue, API = light green, LLM = light purple, data = light orange, offline = light grey.
- Straight or right-angle arrows only. No arrow crosses another arrow or passes through a box.
- Solid arrows = the running app. Dashed arrows = a script run by hand.
- Large text, short labels, tight but even spacing, boxes aligned to a grid. No logos, icons except one
  person figure, 3D or decoration.
- Write only the text given in quotes, spelled exactly. Add no other words.

LAYOUT: a 2-row grid that fills the canvas. Title "ReviewPulse architecture" top left, small.

TOP ROW, left to right, one solid arrow between each neighbour:
1. Person figure "Café owner"
2. Box "Streamlit UI"
3. The largest element: a container "FastAPI" holding six equal cards in 3 columns × 2 rows:
   "Dashboard", "Chat agent (LangGraph)", "Reports + PDF",
   "Reply drafts", "Social posts", "Dispute assistant"
4. Narrow tall box "Analytics queries"
5. Database cylinder "SQLite"
Arrow labels: UI → FastAPI "HTTP"; Analytics → SQLite "read".

BOTTOM ROW:
- Directly under the FastAPI container: purple box "Claude Sonnet", with a two-way solid arrow up to FastAPI.
- Directly under SQLite and Analytics, a grey dashed-border strip "Offline pipeline" holding three small boxes
  joined by dashed arrows, left to right: "Google reviews" → "Ingestion" → "Tagging (Claude Haiku)".
  One dashed arrow goes from "Tagging (Claude Haiku)" straight up into "SQLite", label "reviews + tags".

LEGEND, bottom left corner, small: "Solid: app" "Dashed: run by hand"

Keep everything inside the canvas with no empty quadrant. Readability matters more than detail.
```
