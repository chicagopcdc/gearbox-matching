# Metadata Service

The Gearbox Service provides API for retrieving JSON metadata of GUIDs.

The server is built with [FastAPI](https://fastapi.tiangolo.com/) and packaged with
[Poetry](https://poetry.eustace.io/).

[View API Documentation](http://petstore.swagger.io/?url=https://raw.githubusercontent.com/uc-cdis/metadata-service/master/docs/openapi.yaml)

> **Deployments:** the database migrations are applied by the **gearbox-middleware** image (its
> `gearbox-db-migrate` init container), not by this service, so this service can be deployed or removed
> independently of the schema. The `migrations/` fetched here (and the `alembic` commands below) are for local
> development and the test suite. `migrations/env.py` comes from `gearboxDataModel` and no longer imports this
> package.

## Installation

Install required software:

* [PostgreSQL](PostgreSQL) 9.6 or above
* [Python](https://www.python.org/downloads/) 3.13 or above
* [Poetry](https://poetry.eustace.io/docs/#installation)
* [Git](https://git-scm.com/) (required by `build.py` to fetch migrations)

Then use `poetry install` to install the dependencies. Before that,
a [virtualenv](https://virtualenv.pypa.io/) is recommended.
If you don't manage your own, Poetry will create one for you
during `poetry install`, and you must activate it by:

```bash
poetry shell
```

Fetch the alembic migrations from the `gearboxdatamodel` package:

```bash
python build.py
```

> **Note:** `migrations/` is a generated directory. It is not committed to
> the repository. Re-run `python build.py` after bumping the
> `gearboxdatamodel` rev in `pyproject.toml`, or to start fresh after
> deleting `migrations/`.

## Development

Create a file `.env` in the root directory of the checkout:
(uncomment to override the default)

```python
# DB_HOST = "..."           # default: localhost
# DB_PORT = ...             # default: 5432
# DB_USER = "..."           # default: current user
# DB_PASSWORD = "..."       # default: empty
# DB_DATABASE = "..."       # default: current user
# DB_PORT_TESTING = ...           # default: 5432
# ALLOWED_ISSUERS=http://fence-service/
# USER_API=http://fence-service/
# FORCE_ISSUER                  # default: True
# BYPASS_FENCE                  # default:False
# DEBUG                         # default: False
# TESTING                       # default: False
# BYPASS_FENCE_DUMMYER_USER_ID = ...  # default: 4
```

Fetch migrations and run database schema migration:

```bash
python build.py
alembic upgrade head
```

Run the server with auto-reloading:

```bash
python run.py
```

Try out the API at: <http://localhost:8000/docs>.

## Run tests

Please note that the name of the test database is prepended with "test_", you
need to create that database first:

```bash
psql
CREATE DATABASE test_gearbox;
```

Fetch migrations (required before the first test run on a clean checkout):

```bash
python build.py
```

```bash
pytest --cov=src tests
```

## Develop with Docker

Use Docker compose:

```bash
docker-compose up
```

Run database schema migration as well:

```bash
docker-compose exec app alembic upgrade head
```

Run tests:

```bash
docker-compose exec app pytest --cov=src tests
```

## Deployment

For production, use [gunicorn](https://gunicorn.org/):

```bash
gunicorn gearbox.asgi:app -k uvicorn.workers.UvicornWorker -c gunicorn.conf.py
```

Or use the Docker image built from the `Dockerfile`, using environment variables
with the same name to configure the server.

Other than database configuration, please also set:

```bash
DEBUG=0
ADMIN_LOGINS=alice:123,bob:456
```

Except that, don't use `123` or `456` as the password.

### S3 credentials

The service reads and writes the data bucket (and, in staging, assumes the prod
promotion role) with the access keys in `S3_AWS_ACCESS_KEY_ID` /
`S3_AWS_SECRET_ACCESS_KEY`. If both are empty, boto3 falls back to its default
credential chain, for example an IAM role attached to the pod's service account.

**TODO:** move the AWS deployments from the static keys of the gearbox bot user to
the IAM role of the `gearbox-sa` service account (IRSA). The support is in
cloud-automation (`gen3 kube-setup-gearbox-sa`, switched on with
`"gearbox_irsa": "true"` in the manifest `global` block) and is currently **off**
(`"gearbox_irsa": "false"`) everywhere, so the keys are still in use. Before
switching it on: try it on dev, then point the trust policy of the prod promotion
role at the dev role (`staging_promotion_principal_arn`), and only then delete the
bot user's access keys. Not applicable to deployments outside AWS (for example
OpenShift): those keep the static keys.

## Extending DB
`python -m venv env`

`source env/bin/activate`

`poetry install`

`python build.py`

`alembic revision -m "add_save"`

`docker build -t gearbox:test .`
