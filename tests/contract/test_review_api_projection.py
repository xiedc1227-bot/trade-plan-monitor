"""Verify the review deltas against both frozen monitoring profiles."""

from copy import deepcopy
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator

BEFORE_IMPORT_FLAG = {
    1: (
        "0047bb8347e7f870a6ddbdcccd9f646a73ae2cb0cba224d4a653d16f8901697e",
        "6bca7e9f40e63b107b95855773bec407a9baa3d14465bec888f7a308e293fe0c",
    ),
    2: (
        "9bb24e14762dd2f4d7327cbaa34e260f4b80e07d408c7a3977f597c45d13ae2b",
        "6a904373baafec8ca8538c57d2ed4bf52fad872f2d06b1be1981a6ea6260e280",
    ),
}


def supplement_projection(document):
    result = deepcopy(document)
    fields = result["components"]["schemas"]["ResearchCapabilities"]["properties"]
    assert fields.pop("allowSupplementImport") == {
        "default": True,
        "title": "Allowsupplementimport",
        "type": "boolean",
    }
    return result


def profile_hashes(document, version):
    snapshot = generator.render_openapi_snapshot(document)
    types = generator.render_typescript_contracts(document, monitor_contract_version=version)
    return sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()


@pytest.mark.parametrize("version", [1, 2])
def test_import_flag_preserves_both_profiles(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    assert profile_hashes(supplement_projection(document), version) == BEFORE_IMPORT_FLAG[version]
