# Research Evidence Workstation

I wanted a research interface that could surface incomplete financial evidence without filling gaps or suggesting a trade.

## Demonstration

Requires Python 3.10 or later and a local browser. No accounts, services, or
third-party packages are required.

    python3 -B forge_app.py --port 0

Open the printed loopback URL. Use the included fictional Session Review source and select a session. The review records observation checks and an explicit NO TRADE disposition. Earlier SEC and Treasury evidence is discussed in the case study; extended archival features require lawfully supplied data.

Stop the local server with Ctrl+C.

## An indicator should earn the right to be calculated

**Data flow.** Select an explicit input and review session → check clocks, aging, and usable observations → derive supported measures → write a local audit with normalized input and control fingerprints. The fictional session source and separately retained SEC/Treasury context are not blended into a single observation record.

**Decision and evidence.** The threshold experiment accepts the 30-second quote and withholds the 31-second quote. Averaging stale quotes into a smooth-looking result was rejected because it would hide the eligibility failure. The bar-close volume-weighted feature is a bar approximation, not transaction VWAP. The archival +4 basis-point spread change and fictional +125 basis-point adjustment are different quantities and deliberately displayed separately.

**Sources, limits and next test.** Evidence sources: selected SEC and Treasury records for historical context, authored Alder/Birch examples for the validation workflow. A next step is to reconcile timed transaction-level data with bar estimates under a versioned source contract; the workstation does not provide a licensed transaction feed.

**Reproduce the screened snapshot.** Run `python3 -B forge_app.py --port 0`, open the printed loopback URL, choose Session Review and Two bundled fictional sessions, and inspect supported versus withheld observations and the NO TRADE disposition. Stop with Ctrl+C. No external account is needed. If checks reject an input, inspect the audit instead of overriding its timing policy.

## Checkout map

- [forge_app.py](forge_app.py)

## Visual evidence

No screenshot is bundled with this review snapshot. The professional case study retains the existing labeled visual evidence.

[Professional case study](https://app.notion.com/p/43298b9d18098139ad0ef173cb9ee09c)

## Sources and redistribution

Private review snapshot; no public distribution license is granted here.
