"""Project-specific structural checks, NOT CloudFormation schema/Guard validation."""

from __future__ import annotations

import json
from pathlib import Path


def check(template: dict) -> list[str]:
    errors = []
    resources = template.get("Resources", {})
    parameters = template.get("Parameters", {})
    counts: dict[str, int] = {}
    for name, resource in resources.items():
        kind = resource.get("Type", "")
        counts[kind] = counts.get(kind, 0) + 1
        props = resource.get("Properties", {})
        if kind.startswith(
            (
                "AWS::SQS::",
                "AWS::Lambda::",
                "AWS::Backup::",
                "AWS::AutoScaling::",
                "AWS::ApplicationAutoScaling::",
            )
        ):
            errors.append(
                f"{name}: resource is outside approved PostgreSQL/single-instance topology"
            )
        if kind == "AWS::EC2::Subnet" and props.get("MapPublicIpOnLaunch") is not False:
            errors.append(f"{name}: automatic public IP assignment must be disabled")
        if kind == "AWS::EC2::SecurityGroup":
            if props.get("SecurityGroupIngress") != []:
                errors.append(f"{name}: ingress must use separately reviewable rules")
            if props.get("SecurityGroupEgress") != [
                {
                    "IpProtocol": "icmp",
                    "FromPort": 252,
                    "ToPort": 86,
                    "CidrIp": "127.0.0.1/32",
                    "Description": "Unroutable placeholder removes AWS implicit allow-all egress",
                }
            ]:
                errors.append(f"{name}: implicit outbound traffic must be suppressed")
        if kind == "AWS::EC2::SecurityGroupIngress":
            if not props.get("SourceSecurityGroupId"):
                errors.append(
                    f"{name}: ingress must name an explicit source security group"
                )
            if props.get("IpProtocol") != "tcp" or props.get("FromPort") != props.get(
                "ToPort"
            ):
                errors.append(f"{name}: ingress must use one approved TCP port")
            if props.get("FromPort") not in {443, 8000, 5432}:
                errors.append(f"{name}: unapproved ingress port")
        if kind == "AWS::EC2::SecurityGroupEgress":
            if props.get("CidrIp") == "0.0.0.0/0":
                if not (
                    name == "WorkerPublicHttps"
                    and props.get("GroupId") == {"Ref": "WorkerSecurityGroup"}
                    and props.get("IpProtocol") == "tcp"
                    and props.get("FromPort") == props.get("ToPort") == 443
                ):
                    errors.append(f"{name}: only worker public HTTPS is permitted")
            if props.get("CidrIpv6") == "::/0" or props.get("IpProtocol") in {"-1", -1}:
                errors.append(f"{name}: all-protocol/IPv6 public egress is forbidden")
        if kind == "AWS::EC2::Route":
            if props.get("RouteTableId") in [
                {"Ref": "DataRoutesA"},
                {"Ref": "DataRoutesB"},
            ]:
                errors.append(
                    f"{name}: data subnets may only have the implicit local VPC route"
                )
        if kind == "AWS::EC2::VPCEndpoint":
            if props.get("VpcEndpointType") == "Interface":
                if props.get("SubnetIds") != [{"Ref": "AppSubnetA"}]:
                    errors.append(
                        f"{name}: endpoints must use only the primary app subnet"
                    )
                if props.get("PrivateDnsEnabled") is not True:
                    errors.append(f"{name}: private DNS must be enabled")
            statements = props.get("PolicyDocument", {}).get("Statement", [])
            if not statements:
                errors.append(f"{name}: endpoint requires an explicit policy")
            for statement in statements:
                actions = statement.get("Action", [])
                if isinstance(actions, str):
                    actions = [actions]
                if any("*" in action for action in actions):
                    errors.append(f"{name}: wildcard IAM actions are forbidden")
        if kind == "AWS::EC2::ClientVpnEndpoint":
            if props.get("SplitTunnel") is not True or not props.get(
                "SecurityGroupIds"
            ):
                errors.append(
                    f"{name}: VPN must use split tunnel and an explicit security group"
                )
            if props.get("ConnectionLogOptions", {}).get("Enabled") is not True:
                errors.append(f"{name}: connection audit logging is required")
        if kind == "AWS::RDS::DBInstance":
            if (
                props.get("MultiAZ") is not False
                or props.get("PubliclyAccessible") is not False
            ):
                errors.append(f"{name}: DB must be single-AZ and private")
            if props.get("AvailabilityZone") != {"Ref": "PrimaryAvailabilityZone"}:
                errors.append(f"{name}: DB must use the primary AZ")
        if kind == "AWS::Logs::LogGroup" and not props.get("KmsKeyId"):
            errors.append(f"{name}: logs must reference an encryption key")
        if "com.aws.cloudformation.Context" not in resource.get("Metadata", {}):
            errors.append(f"{name}: missing resource intent/constraints")
    for kind, expected in {
        "AWS::EC2::VPC": 1,
        "AWS::EC2::NatGateway": 1,
        "AWS::EC2::ClientVpnEndpoint": 1,
        "AWS::EC2::ClientVpnTargetNetworkAssociation": 1,
    }.items():
        if counts.get(kind) != expected:
            errors.append(f"Expected exactly {expected} {kind}")
    if len(json.dumps(template).encode()) > 1_048_576:
        errors.append("CloudFormation template exceeds 1 MiB")
    for name in parameters:
        if any(
            part in name.lower()
            for part in ["password", "accesskey", "privatekey", "apikey"]
        ):
            errors.append(
                f"{name}: use a Secrets Manager reference, never a credential parameter"
            )
    return errors


if __name__ == "__main__":
    path = Path(__file__).with_name("network.json")
    findings = check(json.loads(path.read_text(encoding="utf-8")))
    for finding in findings:
        print(finding)
    print(
        f"Project network policy: {len(findings)} finding(s); AWS schema/Guard not evaluated"
    )
    raise SystemExit(bool(findings))
