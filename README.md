# parkrate

San Francisco changes meter prices every few months to keep blocks between 60% and 80% full. parkrate forecasts how full a block will be next week, applies the city's rule, and shows how little one price step changes.

![The demo page](demo/screenshot.png)

## Quick start

```sh
uv run parkrate demo      # offline, writes demo/index.html
uv run pytest
```

To run it on real blocks (about 200 MB, downloaded slowly, one request at a time):

```sh
uv run parkrate fetch
uv run parkrate plan --week 2026-12-21
```

## How it works

1. Payments become the share of a block's spaces paid for, for each hour from 9:00 to 18:00.
2. A ridge regression forecasts that share a week ahead from the same hour in earlier weeks, the block's usual level and recent days.
3. The city's own files give both paid share and estimated occupancy. The typical link between the two turns our forecast into occupancy.
4. The rule: 80% full or more, up 25 cents. Under 60%, down 25 cents. Otherwise no change. The legal range is $1 to $14 an hour.
5. To measure what a step does, blocks just past a cut-off are compared with blocks just short of it in the next published file. They are alike except for the step.

No language model is used.

## Measured results

**What a 25 cent step does to occupancy**, from 6,917 steps since 2024:

| Step | Change | 95% interval |
|---|---|---|
| Up 25 cents | -0.5 points | -1.1 to +0.3 |
| Down 25 cents | +1.4 points | +0.7 to +2.5 |

The effect of a rise is not proven. A cut does fill the block a little. Both are small next to the 20 point target band. As a check we moved the cut-off to 68%, 70% and 72%, where no price changes, and got -0.5, +0.8 and +0.1 points. So effects under about one point are within the noise.

**Forecast one week ahead**, on 150 sampled blocks, 1 October to 26 December 2026, 98,550 block-hours not used for fitting:

| Forecast | Average miss | Right side of the band |
|---|---|---|
| parkrate | 9.89 points | 85.0% |
| Average of the last four weeks | 10.15 points | 84.5% |
| Same hour last week | 12.45 points | 81.6% |
| The city's July figure, months old | | 65.6% |

- The lead over the four-week average is **not proven** (95% interval of the gain -0.14 to +0.41 points). That average is a fair choice too.
- What matters is fresh data. Figures a few months old put far more blocks on the wrong side of the band.
- "Right side of the band" is judged on payments turned into occupancy, not on cars counted in the street.
- The 80% range held 76% of the time.

As a check on step 1, our summer paid share agrees with the city's published one: correlation 0.95 over 450 pairs, averages 32.9% and 33.1%.

## Limits

- Paid is not the same as full. Permit holders, placards and people who don't pay are missing.
- Only blocks with at least 8 single-space meters are used. Blocks with pay stations only are left out.
- From 16:00 to 18:00 the forecast ran 2 to 5 points high in the test months.
- The effect is for one step, seen one file later, for blocks within 10 points of a cut-off. Many steps over years could add up to more.
- One city. This is not advice on what to charge.

## Data

Meter payments, meter list and quarterly rate files from the San Francisco Municipal Transportation Agency. None of it is in this repo. See [DATA_LICENSES.md](DATA_LICENSES.md). The code is under the [MIT licence](LICENSE).
