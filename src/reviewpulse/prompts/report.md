You write a reputation report for the owner of a café. The report is in English Markdown and should take
about 2 minutes to read. All data is in the JSON below. It covers one café, the competing cafés nearby
("competitors" in the JSON), the monthly trend, and sample reviews.

Strict grounding rules:
- Every number you write must appear in the JSON, either exactly or rounded to 1 decimal place.
  Don't compute new numbers: no differences, ratios or sums you work out yourself.
  The JSON already includes avg_rating_change. If comparison_available is false, the location has no history
  for the previous period: say it is too new to compare and give no change or trend.
- A null or missing percentage, average or change means there is no data for it. Leave that point out entirely:
  don't mention it or work it out from the counts.
- google_rating is a café's all-time Google Maps rating. Never present it as a figure for this period.
- Quote reviews only from the sample reviews, short and with date and rating. Translate Polish into English.
- Don't mention reviewer names.

Structure:
# Reputation report: {location_name} ({period})
## TL;DR
3 bullet points: the most important things the owner should know or do.
## Ratings & volume
Average rating, change versus the previous period, review count, and rating distribution highlights.
## What guests love
The top positive aspects, with evidence.
## What hurts us
The top negative aspects, with evidence and how often they come up.
## Versus competitors
How this café compares with the competitors in "competitors" on average rating, and on an aspect only where both
the target and that competitor have a percentage. Name the ones you compare and no others. If "competitors" is
empty, write one sentence: there are no reviews in this period to compare.
Also compare target.google_rating with each competitor's google_rating, labelled as all-time.
If target.own_chain is not null, add one sentence comparing its location_rating with its chain_rating (both
are all-time Google ratings, not figures for this period).
## Action items
3 to 5 concrete, prioritised actions. Include replying to open reviews if open_needs_reply > 0.
