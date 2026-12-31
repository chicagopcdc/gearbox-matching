from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from gearbox.services import match_form as match_form_service


def _display_rules(criterion_id):
    tag = SimpleNamespace(id=1, code="Disease", type="form")
    criterion = SimpleNamespace(
        active=True,
        code=f"criterion_{criterion_id}",
        description=f"Criterion {criterion_id}",
        input_type=SimpleNamespace(render_type="text", data_type="String"),
        tags=[SimpleNamespace(tag=tag)],
        values=[],
    )
    return SimpleNamespace(
        active=True, criterion_id=criterion_id, criterion=criterion, triggered_bys=[]
    )


async def _get_match_form(form_info):
    with patch.object(
        match_form_service, "get_form_info", AsyncMock(return_value=form_info)
    ):
        return await match_form_service.get_match_form(session=None)


@pytest.mark.asyncio
async def test_match_form_without_display_rules_is_empty():
    assert await _get_match_form([]) == {"groups": [], "fields": []}


@pytest.mark.asyncio
async def test_match_form_has_a_field_for_every_display_rule():
    match_form = await _get_match_form([_display_rules(1), _display_rules(2)])

    assert match_form["groups"] == [{"id": 1, "name": "Disease"}]
    assert [field["id"] for field in match_form["fields"]] == [1, 2]
