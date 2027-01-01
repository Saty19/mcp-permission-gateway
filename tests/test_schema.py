from mcp_gateway.policy.schema import validate

SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "pattern": "^C-[0-9]{4}$", "maxLength": 6},
        "amount": {"type": "number", "minimum": 1, "maximum": 100},
        "count": {"type": "integer"},
        "mode": {"enum": ["fast", "safe"]},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["id"],
}


def test_valid_arguments_pass():
    assert validate({"id": "C-1001", "amount": 5, "count": 2, "mode": "safe", "tags": ["a"]}, SCHEMA) == []


def test_missing_required_property():
    assert validate({}, SCHEMA) == ["arguments: missing required property 'id'"]


def test_wrong_type_is_reported():
    assert validate({"id": 42}, SCHEMA) == ["arguments.id: expected string"]


def test_bool_is_not_an_integer():
    assert validate({"id": "C-1001", "count": True}, SCHEMA) == ["arguments.count: expected integer"]


def test_enum_violation():
    assert "must be one of" in validate({"id": "C-1001", "mode": "yolo"}, SCHEMA)[0]


def test_pattern_and_length():
    errors = validate({"id": "X-99999"}, SCHEMA)
    assert any("pattern" in e for e in errors) and any("longer than" in e for e in errors)


def test_number_bounds():
    assert validate({"id": "C-1001", "amount": 0}, SCHEMA) == ["arguments.amount: below minimum 1"]
    assert validate({"id": "C-1001", "amount": 101}, SCHEMA) == ["arguments.amount: above maximum 100"]


def test_strict_mode_rejects_undeclared_properties():
    assert validate({"id": "C-1001", "debug": 1}, SCHEMA) == []
    assert validate({"id": "C-1001", "debug": 1}, SCHEMA, strict=True) == ["arguments: unexpected property 'debug'"]


def test_additional_properties_false_always_enforced():
    schema = {**SCHEMA, "additionalProperties": False}
    assert validate({"id": "C-1001", "x": 1}, schema) == ["arguments: unexpected property 'x'"]


def test_array_items_are_validated():
    assert validate({"id": "C-1001", "tags": ["ok", 3]}, SCHEMA) == ["arguments.tags[1]: expected string"]
