# Research Evidence Workstation

**At 30 seconds the quote qualifies. A second later the workstation withholds it.**

That boundary matters when the chart still looks current. Open Session Review, select a fictional session and compare the observation clock with the review clock. The audit explains which inputs qualified and which calculations had to stop.

The review ends at **NO TRADE**. It records the evidence available for inspection. It cannot route orders.

## Run the example

Requires Python 3.10 or later and a local browser. No accounts, services, or
third-party packages are required.

    python3 -B forge_app.py --port 0

Open the printed loopback URL. Use the included fictional Session Review source and select a session. The review records observation checks and an explicit NO TRADE disposition. Earlier SEC and Treasury evidence is discussed in the case study; extended archival features require lawfully supplied data.

Stop the local server with Ctrl+C.

## Read the audit

Choose **Two bundled fictional sessions** to inspect Alder and Birch. The audit records the normalized input and selected controls. Follow a withheld calculation back to its observation time. Averaging in a stale quote would hide the reason for withholding it.

The volume-weighted measure uses bar closes, so its value can differ from one computed from individual transactions. Keep the historical SEC and Treasury context separate. The archived spread moved four basis points. The 125-basis-point adjustment is a fictional scenario.

## Check the calculations

From the repository root, run the local tests.

    python3 -B -m unittest discover -s tests

Two archival checks require `evidence/replay.json` and `fixtures/forge_msft_10k_facts.json`. The full suite reports two errors without those files. The fictional sessions remain available.
