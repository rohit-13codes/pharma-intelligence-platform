# PIAP demonstration scripts

Record from a disposable loopback database filled only with fictional data. Complete startup in [README.md](README.md#install-and-run-locally). Generate separate administrator, manager and applicant identities. Before recording, prepare a linked supplier and medicine, a sellable batch, a draft purchase order, and a verified applicant awaiting approval. Use the local outbox privately. Close the outbox, developer tools, credential files and any other private windows before recording.

## Three-minute portfolio demonstration

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00–0:25 | Sign in, then open Commercial overview. | “PIAP is an independent, AI-assisted portfolio project. These are fictional sales across four markets. The retail ledger is reported separately.” |
| 0:25–0:55 | Open Medicines, Inventory and Batches. Show a SKU and an eligible batch. | “The ledger tracks dated batches and receipt costs. Sales allocate eligible units by first expiry.” |
| 0:55–1:20 | Preview and post a small demo sale, then open Purchase Orders and the prepared order. | “An invoice shows discount, tax and lot allocation. A different authorized account reviews the purchase order.” |
| 1:20–1:55 | Open Demand Forecasting, Inventory Intelligence and Business Insights. Filter for shortage or replenishment. | “Chronological evaluation selects models. Shortage risk compares sellable inventory with expected lead-time demand. A recommendation includes the inputs behind its proposed quantity.” |
| 1:55–2:25 | Open Financial Analytics and download a monthly CSV. | “Recorded prices and receipt costs feed revenue and COGS. Missing historical costs remain visible as coverage gaps.” |
| 2:25–3:00 | Approve the verified applicant, then open Audit logs with details collapsed. | “Verification and approval activate Viewer access. The audit log connects actions, time and outcome. All of this demonstration runs locally.” |

## Five-minute technical demonstration

1. **0:00–0:35.** Sign in, open the overview, and explain browser session cookies, PostgreSQL-backed permissions and separate commercial and retail grains.
2. **0:35–1:25.** Open a batch and create a small invoice. Preview one unit priced at USD 5.00 at 10% discount and 5% tax. Confirm USD 4.73, then show the actual batch and COGS allocation. If returning the item, inspect its pending quarantine entry.
3. **1:25–2:10.** Submit the prepared draft as Administrator. Open a separate browser context signed in as Manager and approve it. Return as Administrator to order and partially receive against a registered batch.
4. **2:10–3:10.** Open Demand Forecasting and compare validation with held-out metrics. In Inventory Intelligence inspect the stock policy. Filter Business Insights to a replenishment suggestion and discuss lead time, safety stock and expected inbound units.
5. **3:10–4:00.** Inspect Financial Analytics by product, then download a monthly report. Explain why historical cost gaps can leave COGS and margin unavailable.
6. **4:00–4:40.** Approve the verified applicant, show the resulting Viewer grant and review the audit event. Keep collapsed audit details and private mail outside the recording.
7. **4:40–5:00.** Summarize the 25-client run and encrypted 40-table recovery. State that container, hosted CI, external SMTP and cloud deployment remain separate verification steps.

## Reproduce the demo

- Create a supplier-to-medicine link first. Register a lot with manufacture date today or earlier and expiry in the future. Record an opening receipt or receive a purchase against it.
- Use a small valid quantity to demonstrate FEFO. If you want to demonstrate two receipt prices, post two receipts for the same lot and sell across the layer boundary. Keep each return under the original invoice allocation quantity.
- For the account flow, register with a fictional email, open the local development link privately and verify using the selected password. The administrator approves only the verified applicant.
- For a report, select Monthly sales in **Reports and Exports**, then choose CSV, Excel, or PDF. Save demo exports outside the repository.

## Recording on Windows

1. Sign in privately in each required browser context and set the intended browser zoom and resolution. Open a fresh context to capture the untouched sign-in screen if desired.
2. Open Windows Snipping Tool, select **Record**, choose **New**, and select only the application viewport. Start recording and follow the script. If your recorder offers audio, enable the intended microphone and disable unrelated sources.
3. Stop the recording, save the MP4 to a private working folder, and preview it end to end. Review account screens, mail, address bars, download paths and notifications for sensitive information before authorizing a public copy.

The scripts and screenshot gallery are the prepared media deliverables.
