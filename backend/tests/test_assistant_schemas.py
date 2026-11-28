import pytest

pytest.importorskip("pydantic")
from pydantic import ValidationError  # noqa: E402

from app.api.assistant_schemas import ChatIn  # noqa: E402


def _m(*roles):
    return [{"role": r, "content": f"{r} {i}"} for i, r in enumerate(roles)]


def test_valid_conversations():
    assert ChatIn(messages=_m("user")).scopes == []
    assert ChatIn(messages=_m("user", "assistant", "user"), scopes=["loans", "loans", "paper"]).scopes == ["loans", "paper"]


@pytest.mark.parametrize("roles", [("assistant",), ("user", "assistant"), ("user", "user"), ("assistant", "user")])
def test_bad_role_order(roles):
    with pytest.raises(ValidationError):
        ChatIn(messages=_m(*roles))


def test_limits_and_unknown_scope():
    with pytest.raises(ValidationError):
        ChatIn(messages=[])
    with pytest.raises(ValidationError):
        ChatIn(messages=[{"role": "user", "content": "x" * 4001}])
    with pytest.raises(ValidationError):
        ChatIn(messages=[{"role": "user", "content": "   "}])
    with pytest.raises(ValidationError):
        ChatIn(messages=_m("user"), scopes=["everything"])
    long = []
    for i in range(10):
        long += [{"role": "user", "content": "x" * 3000}, {"role": "assistant", "content": "y" * 3000}]
    with pytest.raises(ValidationError):  # 19 messages in the right order, but far too many characters
        ChatIn(messages=long[:18] + [{"role": "user", "content": "z"}])
