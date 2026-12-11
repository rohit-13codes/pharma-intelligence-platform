# Known limitations

| Area | Current boundary |
| --- | --- |
| Data and intended use | Demo activity is synthetic. PIAP is a single-location, single-organization demonstration and uses USD. Recorded forecasts and financial metrics should be interpreted within that dataset. |
| Forecast evaluation | The saved scopes and horizons were compared on historical data from the fictional dataset. Demand signals do not model lost sales, promotions or supplier uncertainty comprehensively. |
| Costs and expiry | Margin is unavailable where historical receipt evidence is insufficient. Expiry losses and quarantine disposal can overlap when a held item is disposed after expiry. |
| Business policy | Stock recommendations are advisory. Real-world release and disposal require validated inspection, authority and quality procedures. GST, multi-currency, multi-location and tenant isolation are proposed. |
| Identity | Password-based authentication, fixed-window PostgreSQL limits, and local demo email are available. MFA and broad proxy/tenant threat validation remain future work. |
| Email and recovery | SMTP was verified against a controlled receiver. Live provider delivery and external retention remain unverified. Local recovery depends on retained secrets and artifacts. |
| Deployment | The active demo is native and loopback-bound. Docker runtime, hosted Actions, external SMTP, off-host backup and AWS deployment remain separate approval and verification gates. |
| Capacity | The benchmark used one Windows machine and a paced read mix with 25 clients. Database pool saturation was observed. Sustained writes and multi-instance operation need dedicated testing. |
| Publication | The source uses MIT. The v1.0.0 GitHub release requires separate owner approval. |
