# AWS demonstration architecture

PIAP uses fictional data for a portfolio demonstration. This design assumes us-east-1, Single-AZ service, low traffic and a user-authorized demonstration hostname.

| Component | Single EC2 instance | EC2 with managed PostgreSQL |
| --- | --- | --- |
| Compute | An ARM64 t4g.medium, 2 vCPU and 4 GiB, with encrypted 30 GiB gp3. Compose runs PostgreSQL, the migration job, FastAPI and Caddy. | A 2 GiB t4g.small can host the serving tier for a light demo. Use the 4 GiB profile if reports or simultaneous services compete for memory. |
| Database | PostgreSQL 17 on the dedicated Compose volume and private container network. | An RDS PostgreSQL 17 db.t4g.micro in private subnets in a DB subnet group. Use 20 GiB encrypted gp3, verified PostgreSQL TLS and a security group allowing TCP 5432 only from the app security group. Migration and runtime logins are separate. |
| Web and network | Use Caddy on EC2 with a user-approved DNS name, HTTPS and narrowly scoped ingress. Ports 80 and 443 are the only potential public listeners. Use Systems Manager for operator access. | Same web tier. RDS has no public address. Use the EC2-to-RDS path and the RDS CA bundle with `sslmode=verify-full`. |
| Backups and models | Encrypt backup bundles before copying to S3. Store forecast artifacts under a separate private prefix and mount them read-only. | RDS automated backups add point-in-time restoration. Retain portable encrypted PostgreSQL archives and signed audit checkpoints as well. |
| Failure domain | An EC2 or volume incident can interrupt the service and requires a recovery drill. | Maintenance and recovery are easier to operate. The proposed Single-AZ topology can still have downtime. |

Use an IAM instance profile and avoid static AWS access keys. The serving identity can read only the authorized model prefix and get its runtime secret. Keep migration credentials, recovery private keys, and audit-signing keys in separate operator roles. Use SSM SecureString for a low-cost private configuration, or Secrets Manager where managed rotation is needed. Use a write-only backup publisher scoped to one bucket prefix and a distinct recovery role with read access.

Apply S3 Block Public Access, object versioning, bucket encryption, a TLS-only bucket policy and an agreed lifecycle. Consider immutable retention for audit objects after validating recovery and cost. CloudWatch can collect structured API logs and alert on 5xx responses, elevated latency, disk pressure, unhealthy EC2/RDS and missing backup success markers. Use short log retention in the demo. Avoid logging query strings, headers, SMTP payloads or secrets. [RDS PostgreSQL](https://aws.amazon.com/rds/postgresql/) · [AWS Systems Manager](https://aws.amazon.com/systems-manager/) · [Amazon S3](https://aws.amazon.com/s3/)

Use the single EC2 option for the initial portfolio demo if the owner can perform a restore drill. Choose RDS when managed backup and database operations are worth the additional cost. Public DNS, AWS resources, verified public certificates, SMTP provider configuration and external bucket authorization require a separate deployment decision.

## Monthly budget estimate

USD, 730 hours per month, On-Demand, us-east-1. These are planning estimates and exclude credits, free-tier eligibility, taxes, domain/DNS fees, SMTP, excess CPU credits, internet transfer, backup overages and paid network appliances. Verify the selected region and architecture in the AWS Pricing Calculator before provisioning. The public IPv4 line uses the rate shown in AWS's VPC pricing example. Compute, storage and log inputs are model assumptions. RDS compute is consistent with the dated reference below. [AWS pricing calculator](https://calculator.aws/) · [VPC pricing](https://aws.amazon.com/vpc/pricing/) · [RDS pricing](https://aws.amazon.com/rds/postgresql/pricing/) · [November 2026 RDS price extract](https://www.cloudroutehq.com/aws/rds-pricing)

| Monthly input | Single EC2 | EC2 + RDS |
| --- | ---: | ---: |
| EC2 Linux ARM64 | $24.53 at $0.0336/hour | $12.26 at $0.0168/hour |
| EC2 volume, 30 GiB | $2.40 | $2.40 |
| One public IPv4, $0.005/hour | $3.65 | $3.65 |
| RDS compute and 20 GiB allocated storage | — | $13.98 |
| S3, assumed 10 GiB, and small request budget | $0.50 | $0.50 |
| CloudWatch and secret management budget | $3.00 | $3.00 |
| Planning total | **$34.08** | **$35.79** |

A 4 GiB EC2 serving tier alongside RDS raises the example total to approximately **$48/month**. Keep budget alerts below the agreed ceiling. Cloud costs and service capacity were not measured in a deployed environment.
