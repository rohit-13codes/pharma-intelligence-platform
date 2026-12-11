# PIAP application screenshots

These captures show the production-built frontend running against an isolated PostgreSQL database populated with fictional fixtures. Desktop images use a 1440 × 1000 viewport. Mobile images use a 390 × 844 viewport. The audit screenshot masks actor and resource identifiers. Password and local email-token inputs were kept out of the captures.

| Workflow | Desktop | Mobile |
| --- | --- | --- |
| Sign-in | [Login](screenshots/login.png) | [Login](screenshots/login-mobile.png) |
| Registration | [Registration](screenshots/registration.png) | [Registration](screenshots/registration-mobile.png) |
| Executive dashboard | [Commercial overview](screenshots/overview.png) | [Commercial overview](screenshots/overview-mobile.png) |
| Catalog | [Medicines](screenshots/medicines.png) | |
| Operations | [Inventory](screenshots/inventory.png) · [Batches](screenshots/batches.png) | [Inventory](screenshots/inventory-mobile.png) |
| Retail analytics | [Advanced Analytics](screenshots/advanced-analytics.png) | |
| Demand planning | [Demand Forecasting](screenshots/demand-forecasting.png) | |
| Stock planning | [Inventory Intelligence](screenshots/inventory-intelligence.png) · [Business Insights](screenshots/business-insights.png) | |
| Commerce | [Sales Management](screenshots/sales-management.png) · [Purchase Orders](screenshots/purchase-orders.png) | |
| Finance and exports | [Financial Analytics](screenshots/financial-analytics.png) · [Reports](screenshots/reports.png) | |
| Administration | [User management](screenshots/users.png) · [Audit logs](screenshots/audit.png) · [Return quarantine](screenshots/quarantine.png) | |

To reproduce, use a seeded, isolated verification database and the built frontend on loopback port 5174. Serve the saved forecast artifacts and run the Day 4 browser workflow first to create fictional commerce and quarantine records. Point `PIAP_BROWSER_CREDS` to private fixture credentials and run `node frontend/tests/portfolio-screenshots.cjs`. Review every new image before publication.
