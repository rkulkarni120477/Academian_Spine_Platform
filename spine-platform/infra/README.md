# Network skeleton

`render_network.py` is the source for `network.json`. Rendering and the project
policy checker make no AWS account/API calls:

```powershell
.\backend\.venv\Scripts\python.exe -B spine-platform/infra/render_network.py
.\backend\.venv\Scripts\python.exe -B spine-platform/infra/policy.py
.\backend\.venv\Scripts\python.exe -B -m pytest -c spine-platform/pytest.ini spine-platform/infra/tests -q
```

Run these from the repository root. No deployment command is included.

## Topology and constraints

The VPC has five non-overlapping /20 subnets derived from a configurable private
10.x.0.0/16: one public subnet, two private app subnets and two isolated data
subnets. Every subnet has an explicit route-table association. One NAT gateway
in the primary public subnet serves the app route tables. Data route tables have
no NAT, internet gateway, IPv6 or default route. Public IP assignment is off.

The secondary app subnet reserves the second AZ required by an internal ALB;
the secondary data subnet meets RDS subnet-group requirements. Application tasks
and the future single-AZ DB remain in the primary AZ, with no replicas or failover.
These are managed-service subnet prerequisites, not an extra deployment of the
application/database. See [ALB requirements](https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/how-elastic-load-balancing-works.html)
and [RDS subnet groups](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_VPC.WorkingWithRDSInstanceinaVPC.html).

This template creates network foundations only. The ALB/listener, API Gateway,
VPC Link, ECS tasks/services, Cognito pool, DB instance, application S3 bucket,
IAM task roles and CloudFront distribution are not created here. Their network
attachment IDs are outputs. Data and runtime provisioning remain later phases.
The VPN is a regional managed service associated with the primary public subnet;
it is not a virtual machine placed in that subnet.

## Allowed flows

| Initiator | Destination | Port | Reason |
|---|---|---|---|
| Future VPC Link ENIs | Internal ALB SG | TCP 443 | JWT-authorized API entry in Phase E |
| Operator VPN | Internal ALB SG | TCP 443 | Private operator access; application authentication remains required |
| Internal ALB SG | API SG | TCP 8000 | Future target/health connection; listener/TLS configuration is Phase E |
| API/worker SGs | DB SG | TCP 5432 | Future TLS PostgreSQL connections; RLS and non-owner runtime roles still mandatory |
| API/worker SGs | Interface endpoint SG | TCP 443 | Private AWS access |
| API/worker SGs | Regional S3 managed prefix list | TCP 443 | S3 gateway and ECR layer downloads |
| Worker SG | Public destinations via NAT | TCP 443 | Future integrated crawler; DNS/IP/redirect SSRF validation required in Phase E |
| Operator VPN | VPC resolver | UDP/TCP 53 | Private DNS only |

There is no world ingress. The localhost ICMP placeholder on each SG removes
AWS's otherwise implicit allow-all outbound rule; real flows use separate rules.
See [AWS's default-egress guidance](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ec2-securitygroup.html).
All resources must use their explicitly assigned SGs; the VPC's auto-created
default SG is not an application attachment option.

Interface endpoints for Bedrock, Bedrock runtime, ECR API/DKR, Secrets Manager
and CloudWatch Logs use only the primary app subnet. An S3 gateway endpoint is
attached only to app route tables. SQS and Lambda endpoints are deliberately
omitted after the user's PostgreSQL-queue and integrated-crawler decisions.
Endpoint policies do not grant task roles permissions: future IAM must constrain
models, log groups, secrets, bucket tenant prefixes and operations independently.

The API currently has no general public HTTPS egress. Cognito JWKS retrieval
needs a reviewed, bounded egress strategy in Phase D/E; it must not be silently
enabled by adding default outbound access. Worker public HTTPS is the sole
public egress exception; SGs cannot enforce URL/DNS/redirect SSRF checks.

## Deployment prerequisites, not supplied values

- Two distinct availability-zone names in the chosen region.
- Existing regional ACM server certificate and client root chain ARNs. Client
  certificates, private keys, rotation/revocation and client distribution are
  operator responsibilities; private key material never belongs in this repo.
- A CloudWatch Logs-compatible KMS key ARN with an appropriate regional service
  policy. VPN logs are encrypted, retained for 30 days and retained on stack
  deletion/replacement; operational access must be restricted.
- The planned application bucket ARN and the AWS-managed regional S3 prefix-list
  ID. Verify their region/account/policy compatibility before deployment.
- Confirm the private VPC range and fixed 172.30.0.0/22 VPN pool do not overlap
  existing corporate/client networks. Changing the fixed VPN pool requires an
  explicit template and policy review.

Mutual-TLS VPN clients receive network authorization for the app subnets and VPC
resolver only; no data-subnet authorization is included. The explicit VPN SG can
reach only ALB HTTPS and DNS. VPN certificates confer no Cognito/tenant roles.

## Validation boundaries

The user explicitly chose to skip installing the missing cfn-lint and cfn-guard.
`policy.py` and mutation tests check project routing/security invariants; they
are **not** CloudFormation schema validation, Guard evaluation, region/endpoint
availability checks or an AWS deployment-readiness assertion. No service-side
CloudFormation validation, change set, account discovery or resource creation
has run. Those checks are required before a separately authorized deployment.

The generated template is approximately 62 KB, above CloudFormation's 51,200-byte
inline body limit and below its 1 MiB S3-backed limit. A future authorized
deployment must use an approved S3 template URL or split the template; no upload
is performed in this phase. All parameters are references/configuration, never
passwords, API keys or private certificate keys.
