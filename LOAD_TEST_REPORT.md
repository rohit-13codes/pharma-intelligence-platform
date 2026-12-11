# Day 7 load test report

## Method

A dedicated Uvicorn process on IPv4 loopback used the seeded PostgreSQL verification database and a restricted runtime login. Each client cycled dashboard, medicine search, inventory, 30-day financials, forecasting and a 30-day CSV report. Requests used persistent HTTP connections and a 650 ms pause after each request. Authentication was measured as a separate login sample and refreshed during the sustained run. The test used fictional data, a single process and HTTP on loopback. HTTPS was verified separately.

| Clients | Measured duration | Requests | HTTP errors | Requests/s | Median | P95 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 40.01 s | 242 | 0 | 6.05 | 90.58 ms | 539.13 ms |
| 10 | 40.01 s | 363 | 0 | 9.07 | 334.92 ms | 1,379.71 ms |
| 25 | 300.81 s | 7,205 | 0 | 23.95 | 288.92 ms | 1,124.71 ms |

At 25 clients, financials had the slowest route P95 at 1,498.68 ms, followed by CSV generation at 1,243.55 ms. All 10 sampled sign-ins across the three phases succeeded. The sustained phase's four sign-ins had a 270.91 ms median and 956.58 ms P95.

| 25-client route | Requests | P95 |
| --- | ---: | ---: |
| Dashboard | 1,200 | 1,060.37 ms |
| Medicine search | 1,201 | 892.51 ms |
| Inventory | 1,199 | 947.34 ms |
| Financial analytics | 1,202 | 1,498.68 ms |
| Forecasting | 1,201 | 714.84 ms |
| CSV report | 1,202 | 1,243.55 ms |

The API used an observed peak of 164.3 MiB resident memory and averaged 0.89 CPU cores over the OS sampling window. This CPU figure covers the API process. A separate PostgreSQL CPU series was not collected. At 25 clients the minimum observed free host memory was 1,174.4 MiB, and the database pool reached 10 checked-out connections. At 5 and 10 clients the observed peaks were 2 and 5. The 50-client phase was skipped given the observed pool and host headroom. Concurrent writes, multi-instance scaling, sustained peak throughput, and production capacity were outside the test.

Run locally with `python scripts/load_sustained.py http://127.0.0.1:<isolated-port> <private-fixture> <new-report.json> --clients 25 --seconds 300`. The runner refuses the active demo ports and stops if sampled free Windows memory drops below 768 MiB. The command uses only its test account for sign-in and exercises read workloads after authentication.
