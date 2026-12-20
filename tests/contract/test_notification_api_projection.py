"""Verify the six notification operations and preserve both previous contracts."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_proposal_api_projection import proposal_projection

NOTIFICATION_PATHS = {
    "/api/v1/notification-targets",
    "/api/v1/notification-targets/{targetId}",
    "/api/v1/notification-targets/{targetId}/test",
    "/api/v1/notification-deliveries",
    "/api/v1/notification-deliveries/{deliveryId}/retry",
}
SCHEMAS = {
    "ExternalAttemptView",
    "ExternalDeliveryPage",
    "ExternalDeliveryView",
    "NotificationConfirmation",
    "NotificationDestinationView",
    "NotificationTargetCreate",
    "NotificationTargetPage",
    "NotificationTargetUpdate",
    "NotificationTargetView",
    "NotificationTestResult",
}
PREVIOUS = {
    1: (
        "522c007d352b1ae7bf6ba57233c1bafcdd78bbeb62bfd48573ea920e898959e6",
        "653bfc70b4c715f2b0321eeff9f2dd9cb4594ad118d9a580ab339e548c5f2ae7",
    ),
    2: (
        "9163dafa243c6fdb32a8dcb8235145346af99527acde8e1fb55a7a0e84fa4094",
        "2c449d66e278cfc68d8753c9114e7c118278aa7bb0e8de0417eb82371d64b3f9",
    ),
}


def notification_projection(document):
    result = proposal_projection(document)
    schemas = result["components"]["schemas"]
    assert NOTIFICATION_PATHS <= result["paths"].keys() and SCHEMAS <= schemas.keys()
    delta = {
        "paths": {name: result["paths"].pop(name) for name in NOTIFICATION_PATHS},
        "schemas": {name: schemas.pop(name) for name in SCHEMAS},
    }
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "71b3f7fcd4c23c7cbf469c37916b568896c265e1bf9eb3adc071d4d777497b52"
    )
    return result


@pytest.mark.parametrize("version", [1, 2])
def test_notification_routes_preserve_previous_contracts(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    prior = notification_projection(document)
    snapshot = generator.render_openapi_snapshot(prior)
    types = generator.render_typescript_contracts(prior, monitor_contract_version=version)
    assert (sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()) == (
        PREVIOUS[version]
    )
    document["paths"]["/api/v1/notification-targets"]["delete"] = {}
    with pytest.raises(AssertionError):
        notification_projection(document)
