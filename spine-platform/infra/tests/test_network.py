import copy
import importlib.util
import ipaddress
import json
from pathlib import Path

import pytest

INFRA = Path(__file__).resolve().parents[1]
ROOT = INFRA.parent
spec = importlib.util.spec_from_file_location("network_policy", INFRA / "policy.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


@pytest.fixture
def template():
    return json.loads((INFRA / "network.json").read_text(encoding="utf-8"))


def evaluate(value, parameters):
    if isinstance(value, dict):
        if "Ref" in value:
            return parameters[value["Ref"]]
        if "Fn::Cidr" in value:
            base, count, host_bits = value["Fn::Cidr"]
            return [
                str(n)
                for n in list(
                    ipaddress.ip_network(evaluate(base, parameters)).subnets(
                        new_prefix=32 - host_bits
                    )
                )[:count]
            ]
        if "Fn::Select" in value:
            index, values = value["Fn::Select"]
            return evaluate(values, parameters)[index]
        if "Fn::Join" in value:
            separator, values = value["Fn::Join"]
            return separator.join(str(evaluate(item, parameters)) for item in values)
        if "Fn::Split" in value:
            separator, text = value["Fn::Split"]
            return evaluate(text, parameters).split(separator)
    return value


def test_project_policy_passes(template):
    assert policy.check(template) == []


@pytest.mark.parametrize(
    "attack",
    [
        "public_ingress",
        "implicit_egress",
        "database_internet",
        "second_nat",
        "sqs",
        "wildcard_action",
        "worker_all_ports",
    ],
)
def test_policy_rejects_unsafe_changes(template, attack):
    resources = template["Resources"]
    if attack == "public_ingress":
        p = resources["AlbApiIngress"]["Properties"]
        del p["SourceSecurityGroupId"]
        p["CidrIp"] = "0.0.0.0/0"
    elif attack == "implicit_egress":
        del resources["ApiSecurityGroup"]["Properties"]["SecurityGroupEgress"]
    elif attack == "database_internet":
        resources["DataInternet"] = copy.deepcopy(resources["AppRoutesADefaultRoute"])
        resources["DataInternet"]["Properties"]["RouteTableId"] = {"Ref": "DataRoutesA"}
    elif attack == "second_nat":
        resources["SecondNat"] = copy.deepcopy(resources["NatGateway"])
    elif attack == "sqs":
        resources["Queue"] = {"Type": "AWS::SQS::Queue", "Properties": {}}
    elif attack == "wildcard_action":
        resources["SecretsEndpoint"]["Properties"]["PolicyDocument"]["Statement"][0][
            "Action"
        ] = ["*"]
    elif attack == "worker_all_ports":
        resources["WorkerPublicHttps"]["Properties"]["IpProtocol"] = "-1"
    assert policy.check(template), f"Did not reject {attack}"


@pytest.mark.parametrize("cidr", ["10.88.0.0/16", "10.254.0.0/16"])
def test_subnets_are_private_nonoverlapping_and_have_explicit_routes(template, cidr):
    resources = template["Resources"]
    parameters = {
        "VpcCidr": cidr,
        "PrimaryAvailabilityZone": "zone-a",
        "SecondaryAvailabilityZone": "zone-b",
    }
    networks = []
    for name, resource in resources.items():
        if resource["Type"] != "AWS::EC2::Subnet":
            continue
        props = resource["Properties"]
        network = ipaddress.ip_network(evaluate(props["CidrBlock"], parameters))
        assert network.subnet_of(ipaddress.ip_network(cidr))
        assert not any(network.overlaps(other) for other in networks)
        assert not network.overlaps(ipaddress.ip_network("172.30.0.0/22"))
        assert props["MapPublicIpOnLaunch"] is False
        assert name + "RouteAssociation" in resources
        networks.append(network)
    assert len(networks) == 5
    assert evaluate(
        resources["ClientVpn"]["Properties"]["DnsServers"][0], parameters
    ) == str(ipaddress.ip_network(cidr).network_address + 2)


def test_two_az_subnets_do_not_add_replicas_or_failover(template):
    resources = template["Resources"]
    kinds = [r["Type"] for r in resources.values()]
    assert "AWS::RDS::DBInstance" not in kinds  # Data provisioning is a later phase.
    assert "AWS::ECS::Service" not in kinds  # Application deployment is Phase E.
    assert sum(k == "AWS::EC2::NatGateway" for k in kinds) == 1
    assert resources["NatGateway"]["Properties"]["SubnetId"] == {"Ref": "PublicSubnetA"}
    assert resources["DatabaseSubnetGroup"]["Properties"]["SubnetIds"] == [
        {"Ref": "DataSubnetA"},
        {"Ref": "DataSubnetB"},
    ]
    assert "DifferentAvailabilityZones" in template["Rules"]


def test_database_has_only_api_worker_ingress_and_no_vpn_authorization(template):
    incoming = [
        r["Properties"]
        for r in template["Resources"].values()
        if r["Type"] == "AWS::EC2::SecurityGroupIngress"
        and r["Properties"]["GroupId"] == {"Ref": "DatabaseSecurityGroup"}
    ]
    assert {r["SourceSecurityGroupId"]["Ref"] for r in incoming} == {
        "ApiSecurityGroup",
        "WorkerSecurityGroup",
    }
    assert all(r["FromPort"] == r["ToPort"] == 5432 for r in incoming)


def test_only_required_service_endpoints_are_present(template):
    endpoints = {
        name: r["Properties"]
        for name, r in template["Resources"].items()
        if r["Type"] == "AWS::EC2::VPCEndpoint"
    }
    assert set(endpoints) == {
        "S3Endpoint",
        "BedrockEndpoint",
        "BedrockRuntimeEndpoint",
        "EcrApiEndpoint",
        "EcrDkrEndpoint",
        "LogsEndpoint",
        "SecretsEndpoint",
    }
    assert endpoints["S3Endpoint"]["RouteTableIds"] == [
        {"Ref": "AppRoutesA"},
        {"Ref": "AppRoutesB"},
    ]
    assert "ApplicationBucketArn" in template["Parameters"]


def test_references_are_declared_and_no_unsupported_endpoint_attributes(template):
    known = set(template["Resources"]) | set(template["Parameters"])

    def walk(value):
        if isinstance(value, dict):
            if "Ref" in value:
                assert value["Ref"] in known or value["Ref"].startswith("AWS::")
            if "Fn::GetAtt" in value:
                name, attribute = value["Fn::GetAtt"]
                assert name in template["Resources"]
                assert template["Resources"][name]["Type"] == "AWS::EC2::EIP"
                assert attribute == "AllocationId"
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(template)


def test_compose_shares_backend_image_and_does_not_expose_database():
    import yaml

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert set(services) == {"api", "worker", "frontend", "postgres"}
    assert services["api"]["image"] == services["worker"]["image"]
    assert services["api"]["build"] == services["worker"]["build"]
    assert "ports" not in services["postgres"]
    assert "POSTGRES_PASSWORD" not in services["postgres"]["environment"]
    assert services["postgres"]["environment"]["POSTGRES_PASSWORD_FILE"].startswith(
        "/run/secrets/"
    )
    for name in ["api", "worker", "frontend"]:
        assert services[name]["read_only"] is True
        assert services[name]["cap_drop"] == ["ALL"]
    assert services["worker"]["command"] == ["python", "-m", "spine_platform.worker"]
