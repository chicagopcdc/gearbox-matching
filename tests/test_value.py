import pytest
import random
from starlette.config import environ
from starlette.status import (
    HTTP_201_CREATED,
    HTTP_409_CONFLICT,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

@pytest.mark.parametrize(
    "data", [ 
        {
            "description": "string",
            "is_numeric": False,
            "value_string": "string",
            "unit_name": "TEST_NEW_UNIT_NAME",
            "operator": "string",
            "active": 1
    }
    ]
)
@pytest.mark.asyncio
def test_create_value(setup_database, client, data):
    """
    Test create value
    """
    fake_jwt = "1.2.3"
    data['description'] = 'PYTEST CREATE VALUE TEST' + str(random.randint(0,9999))
    # add random value string to satisfy unique constraint for test
    data['value_string'] += data['description']
    resp = client.post("/value", json=data, headers={"Authorization": f"bearer {fake_jwt}"})
    resp.raise_for_status()
    assert str(resp.status_code).startswith("20")

@pytest.mark.parametrize(
    "data", [ 
        {
            "description": "string",
            "is_numeric": False,
            "value_string": "Yes",
            "unit_name": "string",
            "operator": "string",
            "active": 1
    }
    ]
)
@pytest.mark.asyncio
def test_create_duplicate_value(setup_database, client, data):
    """
    Test create value
    """
    fake_jwt = "1.2.3"
    data['description'] = 'PYTEST CREATE VALUE TEST' + str(random.randint(0,9999))
    # add random value string to satisfy unique constraint for test
    resp = client.post("/value", json=data, headers={"Authorization": f"bearer {fake_jwt}"})
    assert str(resp.status_code).startswith("50")

@pytest.mark.asyncio
def test_get_values(setup_database, client):
    """
    Test that the /values endpoint returns a 200 and the id of the latest saved obj
    """
    fake_jwt = "1.2.3"
    resp = client.get("/values", headers={"Authorization": f"bearer {fake_jwt}"})
    assert resp.status_code == 200

@pytest.mark.asyncio
def test_get_value(setup_database, client):
    """
    Test that the /values endpoint returns a 200 and the id of the latest saved obj
    """
    fake_jwt = "1.2.3"
    resp = client.get("/value/1", headers={"Authorization": f"bearer {fake_jwt}"})
    assert resp.status_code == 200

@pytest.mark.asyncio
def test_update_value(setup_database, client):
    """
    Test that a value can be updated, but not to a value_string that already exists
    """
    headers = {"Authorization": "bearer 1.2.3"}
    value_string = 'PYTEST UPDATE VALUE TEST' + str(random.randint(0,9999))
    data = {
        "description": value_string,
        "is_numeric": False,
        "value_string": value_string,
        "unit_name": "TEST_NEW_UNIT_NAME",
        "operator": "eq",
        "active": True
    }
    resp = client.post("/value", json=data, headers=headers)
    resp.raise_for_status()
    value_id = resp.json()['id']

    resp = client.post(f"/update-value/{value_id}", json={"value_string": value_string + " NEW"}, headers=headers)
    resp.raise_for_status()
    assert resp.json()['id'] == value_id
    assert resp.json()['value_string'] == value_string + " NEW"
    assert resp.json()['description'] == value_string

    resp = client.post(f"/update-value/{value_id}", json={"value_string": "Yes"}, headers=headers)
    assert resp.status_code == HTTP_500_INTERNAL_SERVER_ERROR

    resp = client.get(f"/value/{value_id}", headers=headers)
    assert resp.json()['value_string'] == value_string + " NEW"

@pytest.mark.asyncio
def test_update_value_not_found(setup_database, client):
    """
    Test that updating a value that does not exist returns an error
    """
    resp = client.post("/update-value/99999999", json={"active": False}, headers={"Authorization": "bearer 1.2.3"})
    assert resp.status_code == HTTP_500_INTERNAL_SERVER_ERROR
