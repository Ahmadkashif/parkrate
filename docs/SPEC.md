# parkrate: what it must do

**User:** a city parking manager who sets meter prices block by block.

**Core idea:** forecast how full each block will be next week, apply the city's own price rule, and measure from past price steps what a step really changes.

## Criteria

1. Meter payments become the share of a block's spaces paid for, hour by hour. Overlapping payments at one space count once.
2. A forecast for a day uses only days at least a week before it.
3. The forecast is tested on later months against last week's value and the average of the last four weeks.
4. The price step follows the published rule: up 25 cents at 80% full or more, down 25 cents below 60%, within the legal range.
5. The effect of a step is measured at the rule's cut-offs, so that drift over time is not mistaken for the effect of the price.
6. The demo runs offline, writes one self-contained page, and labels what is recorded and what is made up.

## Out of scope

Off-street garages, blocks with only pay stations, live sensors, and setting real prices.
