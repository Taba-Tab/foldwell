# Look check: the first screen, before anything else

Judged as if a demanding art director reads along. A point passes with 4 of 5. All pictures come from the real page and were
drawn on the NVIDIA GeForce RTX 3060 Laptop GPU (Chrome, ANGLE, Direct3D 11). They are made with
`node tools/look.ts <folder>` in `frontend/`.

Of rounds 1 and 2 only parts of the pictures were kept. From round 3 on, the whole set is saved.

## Round 1: seen from the front right, like the sketch

![Part of the first picture](round-1-part-of-day.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| Looks like real paper | 3 | The pleats of the roof are right at once, but clothes are speckled and the round tree looks like a broken ball. |
| Beauty of the light | 3 | Clean, and nothing more. Everything is equally bright, and the thick grid is louder than the paper. |
| Composition | 2 | The event runs from the upper left to the lower right, straight into the title block, and the truck is cut off. |
| Clear at small size | 3 | The tent is, the price is not. |
| First impression | 3 | You see that somebody worked hard. You do not smile yet. |

Changed: the view moved to the front left, so the event runs from the lower left to the upper right. Now the two free corners
are exactly those of the headline and of the title block. The camera finds the size and the place by itself and never puts a
piece behind a text. The grid became thinner, and the round trees became six cards in one slot.

## Round 2: seen from the front left

![Left part](round-2-part-of-day-left.webp)
![Right part](round-2-part-of-day-right.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| Looks like real paper | 3 | Chairs, cloths and roof are paper. People still have green hair and noisy clothes, which was a rounding error in the shader. |
| Beauty of the light | 3 | The day works. In the evening the light strings glow, but the dance floor below them stays gray. |
| Composition | 4 | Headline, model and price each have their own corner, and the truck closes the picture at the bottom. |
| Clear at small size | 3 | Two tomato buttons fight for attention, and the measuring numbers hide behind tables. |
| First impression | 4 | The half-open roof explains the company without a word. |

Changed: colors of people are exact, only "Book this plan" is tomato, the date reads like a word, and measuring numbers look for
a free place along their line. The dance floor moved close to the tent, so there is no dead area between them.

## Round 3: the whole set

![Day](round-3-day.webp)
![Evening](round-3-evening.webp)
![During unfolding](round-3-unfold.webp)
![Phone](round-3-phone.webp)
![300 px](round-3-small.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| Looks like real paper | 4 | Thin edges, fold lines, small stands under the people: you could cut it out. |
| Beauty of the light | 3 | The roof glows, but its white stripes turn pink, and the top of the truck is blue-gray. |
| Composition | 4 | Calm. The palm tree touches the headline, and it looks as if it was meant to. |
| Clear at small size | 3 | At 300 px tent and headline are clear, but the price is only a dark smudge. |
| First impression | 4 | Strong by day. The evening is pretty, not yet warm. |

Changed: cream instead of pink light through the roof, less blue light from the sky, work lamps above the truck, a light for the
high tables. The price became the largest thing in the title block after its name, with small cents like on a price tag. The
underlines of the sentence now have one height, and trees that would stand behind a text are left out.

## Round 4: passed

![Day](round-4-day.webp)
![Evening](round-4-evening.webp)
![During unfolding](round-4-unfold.webp)
![Phone](round-4-phone.webp)
![300 px](round-4-small.webp)
![A flat laptop window](round-4-flat-window.webp)
![Close view by day](round-4-close-day.webp)
![Close view in the evening](round-4-close-evening.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| Looks like real paper | 4 | Even at double size there are cut edges, folds and tabs. A little more grain on large white areas would help. |
| Beauty of the light | 4 | The tent is a lantern now, and its light really falls on the ground around it. The day could be a touch warmer. |
| Composition | 4 | One line from the truck to the bar, and both free corners are used. In flat windows the model gets small. |
| Clear at small size | 4 | Tent, headline and price can be named at 300 px. The rest is texture, and that is fine. |
| First impression | 5 | It is a drawing and a paper model at the same moment, and that is the whole company. |

## Compared with the sketches in the brief

| Weak point of the sketch | Now |
| --- | --- |
| The truck is a plain box | Cab with windows, doors, mirrors and lights, a loading ramp, wheels and the company name |
| Chairs are blocky and as white as the tables | Kraft-colored chairs with legs, back and a white cushion |
| Pleats are hardly visible, paper has no thickness | Every stripe is a fold with a light and a dark side, and every panel has a cut edge |
| People look like chess pieces | Flat paper figures with clothes, hair and a small stand, in different heights and skin tones |
| Dead area between tent and dance floor | The dance floor stands directly beside the tent, with a way of 5 ft |
| The title block touches a cocktail table | The camera keeps every piece away from every text |
| In the evening the grid disappears and the truck turns gray | The grid stays visible, and work lamps light the truck |

# Second look check: the planner

Shorter, with questions for a tool: is the drawing readable, are price and state always in sight, do you find the next step in
three seconds, does it stay calm with 180 guests, and what is the first impression?

## Round 1

![An evening gala for 180, cut off at the bottom](planner-round-1.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| Drawing | 2 | The second tent is cut off, and the button claims that this is the whole plan. |
| Price and state | 5 | The title block stands still in its corner, whatever you do. |
| Next step | 4 | One red button. The tabs above it are clear, too. |
| Calm with many pieces | 3 | Two tents do not fit into their cell of the title block. |
| First impression | 3 | It looks like a real drawing board, until you notice that something is missing. |

The reason was not the drawing. Two style files had changed their order after a new page was added, and the wrong one won.
Changed: the shared styles now lie in layers, so their order does not matter any more, and a browser test compares the size of
the drawing with the room it has. Two tents stand below each other in the title block. No two wheelchairs share a round table.

## Round 2: passed

![The same event](planner-round-2-plan.webp)
![The paper model of a garden wedding with one chosen table](planner-round-2-model.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| Drawing | 5 | Everything is there, to scale, with air around it. |
| Price and state | 5 | Unchanged, and that is the point of a title block. |
| Next step | 4 | "Book this plan" is clear. "Save and share" could be found a second faster. |
| Calm with many pieces | 4 | 23 tables, a stage and two tents, and you still see the ways between them. |
| First impression | 5 | You want to move a table. |

# Third look check: the office

## Round 1

![Today](office-round-1-today.webp)
![Trucks of next week](office-round-1-trucks.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| What needs a person now? | 5 | Nine red marks, nine sentences, nine buttons. |
| Could you use it for eight hours? | 4 | Light paper, dark ink, no decoration. Small type on the truck board. |
| Next step in three seconds | 5 | Every line ends with the button that solves it. |
| Dense, but in order | 3 | On the truck board, "10 h 55 min" breaks in the middle, and a warning repeats the name it stands below. |
| Same company as the website | 4 | Same ink, same ruled lines, same title block. Only the blue sheets are smaller. |

Changed: durations hold together, and a warning on a card starts with what is wrong.

## Round 2: passed

![Trucks of this week](office-round-2-trucks.webp)

| Point | Score | Honest sentence |
| --- | --- | --- |
| What needs a person now? | 5 | Unchanged. |
| Could you use it for eight hours? | 4 | Yes. On a large screen the board could use more of the width. |
| Next step in three seconds | 5 | The red mark on Saturday is the first thing you see. |
| Dense, but in order | 4 | Seven days, three trucks and twelve stops, and it still reads like a calendar. |
| Same company as the website | 4 | Unchanged. |

