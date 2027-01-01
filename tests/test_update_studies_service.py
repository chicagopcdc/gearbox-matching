from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from gearboxdatamodel.schemas import StudyUpdates

from gearbox.services import study as study_service

SITE = {
    "name": "Current Site",
    "country": "US",
    "city": "Chicago",
    "state": "IL",
    "zip": "60637",
    "location_lat": 41.5,
    "location_long": -87.25,
}
LINK = {"name": "Current Link", "href": "http://www.example.org/current"}


def _stored_study(id, code):
    site = SimpleNamespace(**SITE)
    removed_site = SimpleNamespace(**{**SITE, "name": "Removed Site"})
    return SimpleNamespace(
        id=id,
        code=code,
        name=f"Study {code}",
        description="description",
        sites=[
            SimpleNamespace(active=True, site=site),
            SimpleNamespace(active=False, site=removed_site),
        ],
        links=[
            SimpleNamespace(active=True, **LINK),
            SimpleNamespace(active=False, name="Removed Link", href="http://www.example.org/removed"),
        ],
        ext_ids=[],
    )


def _incoming_study(code, **overrides):
    return {
        "code": code,
        "name": f"Study {code}",
        "description": "description",
        "active": True,
        "sites": [SITE],
        "links": [LINK],
        "ext_ids": [],
        **overrides,
    }


@pytest.mark.asyncio
async def test_refresh_leaves_sites_and_links_of_unchanged_studies_alone():
    stored = {"UNCHANGED": 1, "CHANGED": 2, "DROPPED": 3}
    updates = StudyUpdates.model_validate(
        {
            "source": "test.gov",
            "studies": [
                _incoming_study("UNCHANGED"),
                _incoming_study("CHANGED", description="new description"),
            ],
        }
    )

    async def get_study_id_by_code(current_session, study_code):
        return stored[study_code]

    with (
        patch.object(study_service, "source_crud", AsyncMock()),
        patch.object(study_service, "study_crud", AsyncMock()) as study_crud,
        patch.object(study_service, "site_crud", AsyncMock()),
        patch.object(study_service, "site_has_study_crud", AsyncMock()) as site_has_study_crud,
        patch.object(study_service, "study_link_crud", AsyncMock()) as study_link_crud,
        patch.object(study_service, "refresh_study_fe_files", AsyncMock()),
    ):
        study_crud.get_study_ids_for_source.return_value = list(stored.values())
        study_crud.get_studies_for_update.return_value = [
            _stored_study(id, code) for code, id in stored.items()
        ]
        study_crud.get_study_id_by_code.side_effect = get_study_id_by_code
        study_crud.get_multi.return_value = []

        await study_service.update_studies(
            session=SimpleNamespace(expire_all=lambda: None), request=None, updates=updates
        )

    for crud in (site_has_study_crud, study_link_crud):
        touched = {id for call in crud.set_active_all_rows.await_args_list for id in call.kwargs["ids"]}
        assert touched == {stored["CHANGED"], stored["DROPPED"]}
        assert all(
            call.kwargs["active_upd"] is False for call in crud.set_active_all_rows.await_args_list
        )
