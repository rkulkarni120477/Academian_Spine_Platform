"""Render the network-only CloudFormation skeleton. Never calls AWS."""

from __future__ import annotations

import json
from pathlib import Path


def ref(name):
    return {"Ref": name}


def sub(value):
    return {"Fn::Sub": value}


def attr(name, field):
    return {"Fn::GetAtt": [name, field]}


def subnet_cidr(index):
    return {"Fn::Select": [index, {"Fn::Cidr": [ref("VpcCidr"), 5, 12]}]}


def build_template():
    resources = {}

    def add(name, kind, properties, why, must, **extra):
        resources[name] = {
            "Type": kind,
            "Metadata": {"com.aws.cloudformation.Context": {"why": why, "must": must}},
            "Properties": properties,
            **extra,
        }

    def output(value, description):
        return {"Value": value, "Description": description}

    parameters = {
        "S3PrefixListId": {
            "Type": "String",
            "AllowedPattern": r"^pl-[a-f0-9]{8,17}$",
            "Description": "AWS-managed S3 prefix list ID for the chosen region; verify before deployment.",
        },
        "PrimaryAvailabilityZone": {
            "Type": "AWS::EC2::AvailabilityZone::Name",
            "Description": "All application tasks, NAT, VPN association and future single-AZ DB use this AZ.",
        },
        "SecondaryAvailabilityZone": {
            "Type": "AWS::EC2::AvailabilityZone::Name",
            "Description": "Subnet placement required by ALB and RDS subnet groups; no extra compute or DB replica.",
        },
        "VpcCidr": {
            "Type": "String",
            "Default": "10.88.0.0/16",
            "AllowedPattern": r"^10\.(?:[0-9]{1,2}|1[0-9]{2}|2[0-4][0-9]|25[0-5])\.0\.0/16$",
            "Description": "Private /16 divided into five /20s. Must not overlap VPN/on-premises networks.",
        },
        "VpnClientCidr": {
            "Type": "String",
            "Default": "172.30.0.0/22",
            "AllowedPattern": r"^172\.30\.0\.0/22$",
            "Description": "Dedicated non-overlapping VPN address pool; review on-premises overlap before deployment.",
        },
        "VpnServerCertificateArn": {
            "Type": "String",
            "AllowedPattern": r"^arn:[^:]+:acm:[^:]+:[0-9]{12}:certificate/.+$",
            "Description": "Existing regional ACM server certificate ARN; never provide private key material.",
        },
        "VpnClientRootCertificateArn": {
            "Type": "String",
            "AllowedPattern": r"^arn:[^:]+:acm:[^:]+:[0-9]{12}:certificate/.+$",
            "Description": "Existing ACM client root certificate chain for operator mutual TLS, not tenant authorization.",
        },
        "LogKmsKeyArn": {
            "Type": "String",
            "AllowedPattern": r"^arn:[^:]+:kms:[^:]+:[0-9]{12}:key/.+$",
            "Description": "Existing key permitting regional CloudWatch Logs encryption; no key material.",
        },
        "ApplicationBucketArn": {
            "Type": "String",
            "AllowedPattern": r"^arn:[^:]+:s3:::[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$",
            "Description": "Future application object bucket ARN for gateway endpoint policy; task roles enforce tenant prefixes.",
        },
    }
    add(
        "Vpc",
        "AWS::EC2::VPC",
        {
            "CidrBlock": ref("VpcCidr"),
            "EnableDnsSupport": True,
            "EnableDnsHostnames": True,
            "Tags": [{"Key": "Name", "Value": sub("${AWS::StackName}-vpc")}],
        },
        "Shared isolation boundary for application and database",
        ["No IPv6 internet path; use tenant isolation above networking"],
    )
    add(
        "InternetGateway",
        "AWS::EC2::InternetGateway",
        {},
        "Public subnet egress for the one NAT gateway",
        ["Never attach public addresses to application/data ENIs"],
    )
    add(
        "InternetGatewayAttachment",
        "AWS::EC2::VPCGatewayAttachment",
        {
            "VpcId": ref("Vpc"),
            "InternetGatewayId": ref("InternetGateway"),
        },
        "Connect the public route table to internet egress",
        ["Only public subnet uses direct IGW route"],
    )

    placements = {
        "PublicSubnetA": (0, "PrimaryAvailabilityZone", "PublicRoutes"),
        "AppSubnetA": (1, "PrimaryAvailabilityZone", "AppRoutesA"),
        "AppSubnetB": (2, "SecondaryAvailabilityZone", "AppRoutesB"),
        "DataSubnetA": (3, "PrimaryAvailabilityZone", "DataRoutesA"),
        "DataSubnetB": (4, "SecondaryAvailabilityZone", "DataRoutesB"),
    }
    for name, (index, az, table) in placements.items():
        add(
            name,
            "AWS::EC2::Subnet",
            {
                "VpcId": ref("Vpc"),
                "AvailabilityZone": ref(az),
                "CidrBlock": subnet_cidr(index),
                "MapPublicIpOnLaunch": False,
                "Tags": [{"Key": "Name", "Value": sub("${AWS::StackName}-" + name)}],
            },
            "Separate routing domains; second-AZ subnets satisfy managed-service placement only",
            ["API/worker and future DB instances remain in primary AZ"],
        )
        add(
            table,
            "AWS::EC2::RouteTable",
            {"VpcId": ref("Vpc")},
            "Explicit routing per subnet tier",
            ["Data tables must never have internet/default routes"],
        )
        add(
            name + "RouteAssociation",
            "AWS::EC2::SubnetRouteTableAssociation",
            {
                "SubnetId": ref(name),
                "RouteTableId": ref(table),
            },
            "Bind each subnet to its intended route policy",
            ["Do not fall back to the VPC main route table"],
        )
    add(
        "PublicDefaultRoute",
        "AWS::EC2::Route",
        {
            "RouteTableId": ref("PublicRoutes"),
            "DestinationCidrBlock": "0.0.0.0/0",
            "GatewayId": ref("InternetGateway"),
        },
        "Reach internet from NAT public subnet",
        ["Not usable from data routes"],
        DependsOn="InternetGatewayAttachment",
    )
    add(
        "NatAddress",
        "AWS::EC2::EIP",
        {"Domain": "vpc"},
        "Address for the one egress NAT",
        ["No second NAT or failover"],
    )
    add(
        "NatGateway",
        "AWS::EC2::NatGateway",
        {
            "SubnetId": ref("PublicSubnetA"),
            "AllocationId": attr("NatAddress", "AllocationId"),
            "ConnectivityType": "public",
        },
        "Single-AZ egress; no NAT redundancy",
        ["Exactly one NAT in primary AZ"],
        DependsOn="InternetGatewayAttachment",
    )
    for table in ["AppRoutesA", "AppRoutesB"]:
        add(
            table + "DefaultRoute",
            "AWS::EC2::Route",
            {
                "RouteTableId": ref(table),
                "DestinationCidrBlock": "0.0.0.0/0",
                "NatGatewayId": ref("NatGateway"),
            },
            "Explicit app-tier egress path through the single NAT",
            ["No data-tier internet route"],
        )
    add(
        "DatabaseSubnetGroup",
        "AWS::RDS::DBSubnetGroup",
        {
            "DBSubnetGroupDescription": "Two-AZ subnet group for a future single-AZ PostgreSQL instance",
            "SubnetIds": [ref("DataSubnetA"), ref("DataSubnetB")],
        },
        "RDS requires subnet coverage in two AZs even with MultiAZ false",
        [
            "Future DB uses PrimaryAvailabilityZone and MultiAZ false; this is not a replica"
        ],
    )

    groups = ["Api", "Worker", "Database", "Endpoint", "Alb", "VpcLink", "Vpn"]
    for group in groups:
        add(
            group + "SecurityGroup",
            "AWS::EC2::SecurityGroup",
            {
                "VpcId": ref("Vpc"),
                "GroupDescription": f"{group} explicit allow-list; default outbound suppressed",
                "SecurityGroupIngress": [],
                "SecurityGroupEgress": [
                    {
                        "IpProtocol": "icmp",
                        "FromPort": 252,
                        "ToPort": 86,
                        "CidrIp": "127.0.0.1/32",
                        "Description": "Unroutable placeholder removes AWS implicit allow-all egress",
                    }
                ],
            },
            "Deny incoming/outgoing traffic unless a separate rule explicitly permits it",
            ["Never allow world ingress or AWS default allow-all egress"],
        )

    def allow(name, source, destination, port, purpose):
        add(
            name + "Ingress",
            "AWS::EC2::SecurityGroupIngress",
            {
                "GroupId": ref(destination + "SecurityGroup"),
                "IpProtocol": "tcp",
                "FromPort": port,
                "ToPort": port,
                "SourceSecurityGroupId": ref(source + "SecurityGroup"),
                "Description": purpose,
            },
            purpose,
            ["Only the named source may initiate this connection"],
        )
        add(
            name + "Egress",
            "AWS::EC2::SecurityGroupEgress",
            {
                "GroupId": ref(source + "SecurityGroup"),
                "IpProtocol": "tcp",
                "FromPort": port,
                "ToPort": port,
                "DestinationSecurityGroupId": ref(destination + "SecurityGroup"),
                "Description": purpose,
            },
            purpose,
            ["Only the named destination and port are permitted"],
        )

    for source in ["Api", "Worker"]:
        allow(
            source + "Database",
            source,
            "Database",
            5432,
            "PostgreSQL only; runtime identity and RLS still mandatory",
        )
        allow(
            source + "Endpoints",
            source,
            "Endpoint",
            443,
            "Private AWS service TLS endpoints",
        )
    allow(
        "VpcLinkAlb",
        "VpcLink",
        "Alb",
        443,
        "Future API Gateway VPC Link to internal TLS listener",
    )
    allow(
        "VpnAlb",
        "Vpn",
        "Alb",
        443,
        "Certificate-authenticated operators reach internal TLS listener only",
    )
    allow(
        "AlbApi",
        "Alb",
        "Api",
        8000,
        "Future ALB target and liveness connection to API container",
    )
    add(
        "WorkerPublicHttps",
        "AWS::EC2::SecurityGroupEgress",
        {
            "GroupId": ref("WorkerSecurityGroup"),
            "IpProtocol": "tcp",
            "FromPort": 443,
            "ToPort": 443,
            "CidrIp": "0.0.0.0/0",
            "Description": "Validated public HTTPS crawling via NAT; SSRF checks required in worker",
        },
        "Integrated crawler must fetch public HTTPS sources",
        [
            "No other public worker ports; application validates DNS, address and every redirect before fetch"
        ],
    )

    # Network plumbing carries no IAM authority. These deny wildcard actions and
    # leave resource authorization to the future least-privilege task roles.
    policies = {
        "BedrockRuntimeEndpoint": (
            "bedrock-runtime",
            ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
            [
                sub("arn:${AWS::Partition}:bedrock:${AWS::Region}::foundation-model/*"),
                sub(
                    "arn:${AWS::Partition}:bedrock:${AWS::Region}:${AWS::AccountId}:inference-profile/*"
                ),
            ],
        ),
        "BedrockEndpoint": (
            "bedrock",
            ["bedrock:GetFoundationModel", "bedrock:ListFoundationModels"],
            ["*"],
        ),
        "SecretsEndpoint": (
            "secretsmanager",
            ["secretsmanager:GetSecretValue"],
            [
                sub(
                    "arn:${AWS::Partition}:secretsmanager:${AWS::Region}:${AWS::AccountId}:secret:*"
                )
            ],
        ),
        "EcrApiEndpoint": (
            "ecr.api",
            [
                "ecr:GetAuthorizationToken",
                "ecr:BatchGetImage",
                "ecr:GetDownloadUrlForLayer",
                "ecr:BatchCheckLayerAvailability",
            ],
            ["*"],
        ),
        "EcrDkrEndpoint": (
            "ecr.dkr",
            [
                "ecr:GetAuthorizationToken",
                "ecr:BatchGetImage",
                "ecr:GetDownloadUrlForLayer",
                "ecr:BatchCheckLayerAvailability",
            ],
            ["*"],
        ),
        "LogsEndpoint": (
            "logs",
            ["logs:CreateLogStream", "logs:PutLogEvents"],
            [
                sub(
                    "arn:${AWS::Partition}:logs:${AWS::Region}:${AWS::AccountId}:log-group:*"
                )
            ],
        ),
    }
    for name, (service, actions, arns) in policies.items():
        add(
            name,
            "AWS::EC2::VPCEndpoint",
            {
                "VpcId": ref("Vpc"),
                "VpcEndpointType": "Interface",
                "ServiceName": sub("com.amazonaws.${AWS::Region}." + service),
                "PrivateDnsEnabled": True,
                "SubnetIds": [ref("AppSubnetA")],
                "SecurityGroupIds": [ref("EndpointSecurityGroup")],
                "PolicyDocument": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": "*",
                            "Action": actions,
                            "Resource": arns,
                            "Condition": {
                                "StringEquals": {
                                    "aws:PrincipalAccount": ref("AWS::AccountId")
                                }
                            },
                        }
                    ],
                },
            },
            "Private service access from primary AZ; not an HA endpoint deployment",
            [
                "No credentials in endpoint policies; task-role resource scoping is still required"
            ],
        )
    add(
        "S3Endpoint",
        "AWS::EC2::VPCEndpoint",
        {
            "VpcId": ref("Vpc"),
            "VpcEndpointType": "Gateway",
            "ServiceName": sub("com.amazonaws.${AWS::Region}.s3"),
            "RouteTableIds": [ref("AppRoutesA"), ref("AppRoutesB")],
            "PolicyDocument": {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": "*",
                        "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
                        "Resource": [sub("${ApplicationBucketArn}/tenants/*")],
                        "Condition": {
                            "StringEquals": {
                                "aws:PrincipalAccount": ref("AWS::AccountId")
                            }
                        },
                    },
                    {
                        "Effect": "Allow",
                        "Principal": "*",
                        "Action": ["s3:ListBucket"],
                        "Resource": ref("ApplicationBucketArn"),
                        "Condition": {
                            "StringLike": {"s3:prefix": ["tenants/*"]},
                            "StringEquals": {
                                "aws:PrincipalAccount": ref("AWS::AccountId")
                            },
                        },
                    },
                    {
                        "Effect": "Allow",
                        "Principal": "*",
                        "Action": ["s3:GetObject"],
                        "Resource": [
                            sub(
                                "arn:${AWS::Partition}:s3:::prod-${AWS::Region}-starport-layer-bucket/*"
                            )
                        ],
                    },
                ],
            },
        },
        "Tenant-keyed object access plus read-only ECR image layer downloads",
        [
            "No bucket-wide object wildcard; tenant-specific task-role constraints required before runtime use"
        ],
    )
    add(
        "S3HttpsEgress",
        "AWS::EC2::SecurityGroupEgress",
        {
            "GroupId": ref("ApiSecurityGroup"),
            "IpProtocol": "tcp",
            "FromPort": 443,
            "ToPort": 443,
            "DestinationPrefixListId": ref("S3PrefixListId"),
            "Description": "S3 TLS through regional gateway endpoint",
        },
        "S3 gateway endpoints use prefix lists, not endpoint security groups",
        ["Do not replace with all-internet egress"],
    )
    add(
        "WorkerS3HttpsEgress",
        "AWS::EC2::SecurityGroupEgress",
        {
            "GroupId": ref("WorkerSecurityGroup"),
            "IpProtocol": "tcp",
            "FromPort": 443,
            "ToPort": 443,
            "DestinationPrefixListId": ref("S3PrefixListId"),
            "Description": "S3 TLS through regional gateway endpoint",
        },
        "Support worker artifacts and ECR layers through the S3 endpoint",
        ["Bucket/tenant permissions remain IAM enforced"],
    )

    add(
        "VpnLogs",
        "AWS::Logs::LogGroup",
        {
            "LogGroupName": sub("/academian/${AWS::StackName}/vpn"),
            "RetentionInDays": 30,
            "KmsKeyId": ref("LogKmsKeyArn"),
        },
        "Encrypted, retained audit logs for operator VPN sessions",
        ["No credentials or certificate key material in logs"],
        DeletionPolicy="Retain",
        UpdateReplacePolicy="Retain",
    )
    add(
        "VpnLogStream",
        "AWS::Logs::LogStream",
        {"LogGroupName": ref("VpnLogs")},
        "VPN connection logging sink",
        ["Restrict operational access; logs contain connection metadata"],
    )
    add(
        "ClientVpn",
        "AWS::EC2::ClientVpnEndpoint",
        {
            "Description": sub(
                "${AWS::StackName} operator VPN; no tenant permissions implied"
            ),
            "ClientCidrBlock": ref("VpnClientCidr"),
            "VpcId": ref("Vpc"),
            "ServerCertificateArn": ref("VpnServerCertificateArn"),
            "AuthenticationOptions": [
                {
                    "Type": "certificate-authentication",
                    "MutualAuthentication": {
                        "ClientRootCertificateChainArn": ref(
                            "VpnClientRootCertificateArn"
                        ),
                    },
                }
            ],
            "ConnectionLogOptions": {
                "Enabled": True,
                "CloudwatchLogGroup": ref("VpnLogs"),
                "CloudwatchLogStream": ref("VpnLogStream"),
            },
            "SecurityGroupIds": [ref("VpnSecurityGroup")],
            "SplitTunnel": True,
            "TransportProtocol": "udp",
            "VpnPort": 443,
            "DnsServers": [
                {
                    "Fn::Join": [
                        ".",
                        [
                            {"Fn::Select": [0, {"Fn::Split": [".", ref("VpcCidr")]}]},
                            {"Fn::Select": [1, {"Fn::Split": [".", ref("VpcCidr")]}]},
                            "0",
                            "2",
                        ],
                    ]
                }
            ],
        },
        "Operator access with existing ACM certificates; one target network association",
        [
            "No public DB access; authorization restricted to app subnets; certificate lifecycle is an operator prerequisite"
        ],
    )
    resolver_cidr = {
        "Fn::Join": ["", [resources["ClientVpn"]["Properties"]["DnsServers"][0], "/32"]]
    }
    add(
        "VpnAssociation",
        "AWS::EC2::ClientVpnTargetNetworkAssociation",
        {
            "ClientVpnEndpointId": ref("ClientVpn"),
            "SubnetId": ref("PublicSubnetA"),
        },
        "Associate the regional VPN service with the one public subnet",
        ["No second association or VPN failover"],
    )
    for name in ["AppSubnetA", "AppSubnetB"]:
        add(
            name + "VpnAuthorization",
            "AWS::EC2::ClientVpnAuthorizationRule",
            {
                "ClientVpnEndpointId": ref("ClientVpn"),
                "TargetNetworkCidr": subnet_cidr(placements[name][0]),
                "AuthorizeAllGroups": True,
                "Description": "Certificate holders may route to app tier only; security groups restrict reachable services",
            },
            "Mutual-certificate clients can reach the app networks, not the data tier",
            ["Network authorization is not application or tenant authorization"],
            DependsOn="VpnAssociation",
        )
    add(
        "VpnDnsAuthorization",
        "AWS::EC2::ClientVpnAuthorizationRule",
        {
            "ClientVpnEndpointId": ref("ClientVpn"),
            "TargetNetworkCidr": resolver_cidr,
            "AuthorizeAllGroups": True,
            "Description": "VPC resolver only for private application DNS",
        },
        "Resolve private application hostnames using the VPC resolver",
        ["This does not authorize the rest of the public subnet"],
        DependsOn="VpnAssociation",
    )
    for protocol in ["tcp", "udp"]:
        add(
            "VpnDns" + protocol.title(),
            "AWS::EC2::SecurityGroupEgress",
            {
                "GroupId": ref("VpnSecurityGroup"),
                "IpProtocol": protocol,
                "FromPort": 53,
                "ToPort": 53,
                "CidrIp": resolver_cidr,
                "Description": "VPC resolver DNS only",
            },
            "Explicit operator DNS path",
            ["No general public DNS egress"],
        )

    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Academian network skeleton: one NAT and single-AZ workload placement, isolated data subnets, private endpoints and operator VPN. No deployment is authorized.",
        "Metadata": {
            "AWSToolsMetrics": {"AWSAgentToolkit": "aws-cloudformation@3"},
            "com.aws.cloudformation.Context": {
                "must": [
                    "No HA/DR, replicas, SQS or Lambda",
                    "All future tasks and DB use primary AZ",
                    "No world ingress or default outbound permission",
                ],
                "ref": [
                    {
                        "at": "README.md",
                        "has": "network intent, prerequisites and deferred resources",
                    }
                ],
            },
        },
        "Parameters": parameters,
        "Rules": {
            "DifferentAvailabilityZones": {
                "Assertions": [
                    {
                        "Assert": {
                            "Fn::Not": [
                                {
                                    "Fn::Equals": [
                                        ref("PrimaryAvailabilityZone"),
                                        ref("SecondaryAvailabilityZone"),
                                    ]
                                }
                            ]
                        },
                        "AssertDescription": "ALB and RDS subnet groups require two distinct AZs; workloads remain in the primary AZ.",
                    }
                ]
            }
        },
        "Resources": resources,
        "Outputs": {
            "VpcId": output(ref("Vpc"), "VPC for future services"),
            "PrimaryAppSubnetId": output(
                ref("AppSubnetA"), "Only subnet for future API/worker tasks"
            ),
            "AlbSubnetIds": output(
                {"Fn::Join": [",", [ref("AppSubnetA"), ref("AppSubnetB")]]},
                "Two-AZ ALB subnets; no extra app tasks",
            ),
            "DatabaseSubnetGroupName": output(
                ref("DatabaseSubnetGroup"), "Subnet group for the future single-AZ DB"
            ),
            "PrimaryAvailabilityZone": output(
                ref("PrimaryAvailabilityZone"),
                "Required placement for application tasks and DB instance",
            ),
            **{
                group + "SecurityGroupId": output(
                    ref(group + "SecurityGroup"),
                    f"{group} security group for future resources",
                )
                for group in groups
            },
            "ClientVpnEndpointId": output(
                ref("ClientVpn"),
                "Operator VPN endpoint; configure existing certificates before deployment",
            ),
        },
    }


if __name__ == "__main__":
    destination = Path(__file__).with_name("network.json")
    destination.write_text(
        json.dumps(build_template(), indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Rendered {destination.name}: {destination.stat().st_size} bytes; no AWS calls"
    )
