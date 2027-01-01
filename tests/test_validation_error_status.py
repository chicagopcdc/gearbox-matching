import pytest
from fastapi import HTTPException

from gearbox.services.raw_criteria import create_raw_criteria
from gearbox.services.study_version import raise_and_return
from gearbox.util.qc import PublishStudyMessage


def test_publish_errors_are_returned_with_status_422():
    with pytest.raises(HTTPException) as error:
        raise_and_return(publish_errors=[PublishStudyMessage(message="Missing display rules")])

    assert error.value.status_code == 422
    assert error.value.detail["publish_errors"] == [
        {"message": "Missing display rules", "details": None}
    ]


@pytest.mark.asyncio
async def test_raw_criteria_with_an_invalid_schema_returns_status_422():
    with pytest.raises(HTTPException) as error:
        await create_raw_criteria(session=None, raw_criteria_str="{}", user_id=1)

    assert error.value.status_code == 422
    assert "schema validation failed" in error.value.detail
