# Speed and sizes

All numbers were measured on 24 and 25 December 2026 with the built application on one laptop: 16 processor cores, NVIDIA GeForce RTX 3060 Laptop, Windows 11,
Chrome with the real graphics card (Direct3D 11). A slower computer gives slower numbers. **No real phone was used.** Phone numbers come from Lighthouse, which slows this computer down.

To measure again, start the application and run `node tools/measure.ts load`, `frames` or `answers` in the folder `frontend`.

## What a visitor downloads

Compressed, first visit, without a cache:

| Page | Scripts | Everything |
| --- | ---: | ---: |
| Home on a computer | 13.3 KB, and 129.6 KB for the paper model when the page is quiet | 356.7 KB |
| Home on a phone | 8.9 KB, no 3D before somebody asks for it | 203.0 KB |
| One rental item | 4.1 KB | 220.1 KB |
| Planner | 87.6 KB | 247.2 KB |
| Customer portal | 104.9 KB | 194.9 KB |
| Office | 120.2 KB | 214.2 KB |
| Crew | 105.7 KB | 196.5 KB |
| Proof | 6.3 KB | 106.1 KB |

Nothing jumps while a page loads: the layout shift was between 0.000 and 0.015 (good is below 0.1).

## Lighthouse, phone settings

The middle of three runs. For this test the pages were allowed in search engines, which the demo does not allow by default.

| Page | Speed | Accessibility | Good practice | Search | Largest content |
| --- | ---: | ---: | ---: | ---: | ---: |
| Home | 97 (97, 97, 99) | 100 | 100 | 100 | 2.0 s |
| One rental item | 99 | 100 | 100 | 100 | 2.0 s |
| One town | 99 | 100 | 100 | 100 | 1.9 s |

## The paper model

An event with 300 guests at 1920 × 1080 pixels, 14 lamps. For 60 pictures a second, one picture may take 16.7 ms.

| What happens | Usual picture | Longest | Longer than 25 ms |
| --- | ---: | ---: | ---: |
| It stands still | 3.3 ms | 4.1 ms | 0 |
| Turning | 3.4 ms | 26.7 ms | 3 |
| Opening the roof | | 43.4 ms | 1 |
| Folding | | 23.3 ms | 0 |
| Other number of guests | | 29.9 ms | 4 |

The first screen needs 73 draw calls by day and 74 in the evening. When nothing moves, nothing is drawn.

## Answers of the server

| What | Usual | 95 of 100 are faster than | Goal | |
| --- | ---: | ---: | ---: | --- |
| Draw an event for 300 guests | 52.8 ms | 54.1 ms (longest) | 300 ms | met |
| Price and free days, 20 visitors working at the same time | 53.4 ms | 131.9 ms | 150 ms | met |
| New drawings, 20 visitors working at the same time | | 243.4 ms | | |
| All 20 visitors in the same instant | 357.6 ms | 621.1 ms | | the worst case |
| A private copy of the whole company | 414.5 ms | 548.5 ms (longest) | 1 s | met |

Memory of the application under this load: 140 MB, at most 142 MB (goal: below 400 MB). A new demo company with its whole story needs about 40 seconds.

## What makes it fast

- Public pages are finished HTML with small scripts. React loads only for planner, portal, office and crew.
- The paper model waits until the page is quiet, and is not loaded on phones, with data saving, or without a graphics card.
- Every kind of paper piece is one draw call, no matter how many chairs there are. A quiet picture is refined for a moment and then stays.
- Free days are one row for each item and day, so nobody has to add up old orders.
- A private copy is made inside of the database, without sending rows to the application and back.
- Pictures exist in several sizes in AVIF, with WebP for older browsers.
