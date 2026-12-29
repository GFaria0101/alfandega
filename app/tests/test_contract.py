"""The code must implement exactly what api/openapi.yaml promises."""

import yaml
from openapi_spec_validator import validate

from alfandega import api, config

CONTRACT = yaml.safe_load(config.CONTRACT.read_text(encoding="utf-8"))
SCHEMAS = CONTRACT["components"]["schemas"]


def application():
    return api.create_app(config.Settings(database_url="postgresql://unused", api_key="k", amqp_url="", ca_file=""))


def test_contract_is_valid_openapi():
    validate(CONTRACT)


def test_every_operation_exists_on_both_sides():
    promised = {(path, method) for path, operations in CONTRACT["paths"].items() for method in operations}
    implemented = {
        (route.path, method.lower())
        for route in application().routes
        for method in getattr(route, "methods", ())
        if method != "HEAD" and not route.path.startswith(("/docs", "/openapi"))
    }
    assert implemented == promised


def test_request_models_match():
    models = {"NewDeclaration": api.NewDeclaration, "Item": api.Item, "Decision": api.Decision}
    limits = ("pattern", "minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems", "type")
    for name, model in models.items():
        actual = model.model_json_schema()
        assert set(actual["properties"]) == set(SCHEMAS[name]["properties"])
        assert set(actual["required"]) == set(SCHEMAS[name]["required"])
        for field, promised in SCHEMAS[name]["properties"].items():
            for limit in limits:
                if limit in promised and "$ref" not in actual["properties"][field]:
                    assert actual["properties"][field].get(limit) == promised[limit], (name, field, limit)


def test_statuses_match():
    assert [status.value for status in api.Status] == SCHEMAS["Status"]["enum"]


def test_the_service_serves_the_contract_file():
    assert application().openapi() == CONTRACT
