# Data sources and terms

The MIT licence covers the code only.

| What | Source | Terms |
|---|---|---|
| Meter payments, 2026 | https://data.sf.gov/d/imvp-dq3v | Dataset page: "Open Data Commons Public Domain Dedication and License", http://opendatacommons.org/licenses/pddl/1.0/ |
| Parking meters | https://data.sf.gov/d/8vzz-qzz9 | The same |
| Quarterly rate change files, 2024 to 2026 | Linked from https://www.sfmta.com/notices/citywide-meter-rate-adjustments | No licence given. Site terms (https://www.sfmta.com/terms-of-use): "All editorial and creative assets on this website, including the code used to create web pages, are protected by US and international copyright laws. The SFMTA reserves all rights to this content." We use facts from them (rates, occupancy, paid share) and ship no copy |
| Price rule and legal range | https://www.sfmta.com/media/42502 (resolution text for section 402) | Read for facts: "between $1.00 an hour and $13 an hour effective July 1, 2025. Each year thereafter, the SFMTA shall increase the maximum rate by $1 per year." |

- **Read:** the first three on 2026-12-30, the resolution on 2026-12-31. The copy of the resolution carries no number.
- **Fetched:** 2026-12-30 and 2026-12-31, for a sample of 150 blocks, through the documented API one request at a time, with a pause between requests and a generic client name. `parkrate fetch` does the same.
- **In this repo:** no payments, no rate files and no block names. `model.json` holds weights and averages over all blocks, and `results.json` holds summary scores. The blocks in the demo are made up.

The City and County of San Francisco and the SFMTA do not endorse this project.
