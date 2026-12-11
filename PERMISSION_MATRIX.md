# PIAP default permission matrix

Administrators keep all permissions. An administrator can edit the defaults of the five other roles in **Roles and permissions**. User management, role management and audit access remain administrator-only. A user with several roles receives the union of their grants.

| Permission | Administrator | Manager | Pharmacist | Inventory Manager | Data Analyst | Viewer |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Commercial dashboard, catalog and inventory read | Yes | Yes | Yes | Yes | Yes | Yes |
| Medicine and supplier management | Yes | Yes |  | Yes |  |  |
| Batch creation | Yes |  |  | Yes |  |  |
| Inventory disposal | Yes |  |  | Yes |  |  |
| Sales history and transactions | Yes | Yes | Yes |  |  |  |
| Returns and full reversals | Yes | Yes |  |  |  |  |
| Purchase order read, create and submit | Yes | Yes |  | Yes |  |  |
| Purchase order approval or rejection | Yes | Yes |  |  |  |  |
| Goods receipt | Yes |  |  | Yes |  |  |
| Financial analytics and supplier performance | Yes | Yes |  |  | Yes |  |
| Forecasting and insights | Yes | Yes |  |  | Yes |  |
| Data import | Yes | Yes |  |  |  |  |
| Report exports | Yes | Yes |  |  | Yes |  |
| Return quarantine read | Yes | Yes | Yes | Yes |  |  |
| Return release or disposal | Yes | Yes |  |  |  |  |
| User, role and audit administration | Yes |  |  |  |  |  |

Purchase review requires both purchase access and approval permissions. For Day 5 orders, the creator is excluded from the review decision. Historical orders retain their prior events and may lack creator attribution. Final inspection decisions require quarantine management permission. A report also requires access to its underlying subject area. All active accounts can view their profile, change their password and sign out.

Verified applicants await an administrator decision before Viewer access is granted. The catalog, inventory and batch screens display mutation controls only when their corresponding API grant is present. The server remains authoritative.
