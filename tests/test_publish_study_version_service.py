import contextlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from gearbox.services import study_version as study_version_service
from gearboxdatamodel.util.types import AdjudicationStatus, EchcAdjudicationStatus


class PublishBlocked(Exception):
    def __init__(self, publish_errors=None, publish_warnings=None):
        self.publish_errors = publish_errors or []
        self.publish_warnings = publish_warnings or []


def _block_publishing(**messages):
    raise PublishBlocked(**messages)


def _staged_criterion(**overrides):
    fields = {
        "code": "age",
        "text": "Age over 18",
        "criterion_id": 1,
        "criterion_adjudication_status": AdjudicationStatus.ACTIVE,
        "echc_adjudication_status": EchcAdjudicationStatus.ACTIVE,
        "echc_ids": [10],
        "echc_value_ids": [5],
        "criterion_value_ids": [5],
    }
    return SimpleNamespace(**{**fields, **overrides})


async def _publish(staging, ignore_warnings, unfinished=()):
    """Publish a study version and return the mock that would set it to active."""
    service = study_version_service
    study_version = SimpleNamespace(
        id=1,
        study_id=2,
        eligibility_criteria_id=3,
        study_algorithm_engine=SimpleNamespace(algorithm_logic="{}"),
    )
    update_study_version = AsyncMock()
    returns = [
        (service.study_version_crud, "get", study_version),
        (service.study_version_crud, "get_multi", []),
        (service.el_criteria_has_criterion_crud, "get_echc_by_ec_id", []),
        (service.criterion_staging_crud, "get_criterion_staging_by_ec_id", staging),
        (service.criterion_staging_service, "get_criterion_staging_inactive_criterion", []),
        (service.criterion_staging_service, "get_criterion_staging_by_ec_id", staging),
        (
            service.criterion_staging_service,
            "get_criterion_staging_by_echc_criterion_adjudication_status",
            list(unfinished),
        ),
        (service.study_algorithm_engine_service, "validate_eligibility_criteria_ids", []),
        (service.study_algorithm_engine_service, "find_unused_eligibility_criteria", []),
        (
            service.criterion_service,
            "get_criteria",
            [SimpleNamespace(code="age", display_rules=[object()])],
        ),
        (
            service.echc_service,
            "get_el_criteria_has_criterions_by_ecid",
            [SimpleNamespace(id=10)],
        ),
        (service.value_service, "get_values", [SimpleNamespace(id=5)]),
        (service.study_service, "update_study", None),
        (service.eligiblity_criteria_service, "update_eligibility_criteria", None),
    ]
    with contextlib.ExitStack() as stack:
        for target, name, value in returns:
            stack.enter_context(patch.object(target, name, AsyncMock(return_value=value)))
        stack.enter_context(patch.object(service, "update_study_version", update_study_version))
        stack.enter_context(patch.object(service, "raise_and_return", _block_publishing))
        await service.publish_study_version(
            session=None, request=None, study_version_id=1, ignore_warnings=ignore_warnings
        )
    return update_study_version


@pytest.mark.asyncio
@pytest.mark.parametrize("ignore_warnings", [True, False])
async def test_publish_errors_block_publishing(ignore_warnings):
    staging = [
        _staged_criterion(),
        _staged_criterion(code="stage", criterion_adjudication_status=AdjudicationStatus.NEW),
    ]

    with pytest.raises(PublishBlocked) as blocked:
        await _publish(staging, ignore_warnings)

    (publish_error,) = blocked.value.publish_errors
    assert [detail.code for detail in publish_error.details] == ["stage"]


@pytest.mark.asyncio
async def test_errors_and_warnings_are_reported_together():
    staging = [_staged_criterion(echc_value_ids=[404])]

    with pytest.raises(PublishBlocked) as blocked:
        await _publish(staging, ignore_warnings=False, unfinished=[_staged_criterion()])

    assert len(blocked.value.publish_errors) == 1
    assert len(blocked.value.publish_warnings) == 1


@pytest.mark.asyncio
async def test_warnings_block_publishing_unless_ignored():
    staging, unfinished = [_staged_criterion()], [_staged_criterion()]

    with pytest.raises(PublishBlocked) as blocked:
        await _publish(staging, ignore_warnings=False, unfinished=unfinished)
    assert blocked.value.publish_errors == []
    assert len(blocked.value.publish_warnings) == 1

    update_study_version = await _publish(staging, ignore_warnings=True, unfinished=unfinished)
    update_study_version.assert_awaited_once()
