# Markopolo FDE: a safe first version of an AI support agent

Take-home assignment for Markopolo AI. A retail group with three brands, Aurora, ByteKart and GreenLeaf, answers customer messages in Bangla, Banglish and English. This service is the first safe version of an agent that answers those messages: it replies in the customer's language, it acts only where the rules allow it, and nothing happens twice.

**Status: work in progress.** The table below says what works today.

## What works today

| Piece | State |
|---|---|
| A service with a health check | Runs |
| The database, the service and the client's payment provider, started together | Runs |
| The payment provider, exactly as delivered | Pinned by a test |
| Lint, unit tests and a container build on every push | In CI |

Everything else in the brief is still to come.

## Run it

You need Docker with Compose. Nothing else.

```sh
cp .env.example .env      # then change the database password
docker compose up --build --detach
curl http://127.0.0.1:8765/health
```

The service answers on `http://127.0.0.1:8765`. If that port is busy on your machine, set `APP_PORT` to a free one in `.env`.

That starts three containers:

| Container | What it is | Reachable from |
|---|---|---|
| `app` | The service | `http://127.0.0.1:8765`, on this machine |
| `postgres` | The database | Only from inside the private network |
| `payments` | The client's payment provider, `mock_payments.py`, unchanged | Only from inside the private network |

The database and the payment provider sit on a network with no route to the internet. The service alone can call out, because it needs the model providers.

## Test it

```sh
docker compose run --rm test                       # pytest
docker compose run --rm test ruff check .          # lint
docker compose run --rm test ruff format --check . # formatting
```

## Dependencies

Exact versions of every package live in `requirements.txt` (runtime) and `requirements-dev.txt` (runtime plus test tools). The container image and CI both install from these files, so a build today equals a build next month.

To upgrade, change the version range in `pyproject.toml` if needed, then run `sh scripts/lock.sh` and read the diff before committing it.

## If Docker complains

**"all predefined address pools have been fully subnetted"** means Docker has no room for another network on your machine. `docker network prune` removes networks that no container is using, and Compose projects recreate theirs when they start.

**"port is already allocated"** means another container already publishes that port. Set `APP_PORT` to a free port in `.env`.

## Layout

| Path | What lives there |
|---|---|
| `app/` | The service |
| `vendor/mock_payments.py` | The client's payment provider, byte for byte as delivered |
| `tests/` | Unit tests |
| `compose.yaml`, `Dockerfile`, `Dockerfile.payments` | How it runs, here and on the server |
| `requirements.txt`, `requirements-dev.txt` | Exact versions of every package |
| `scripts/lock.sh` | Regenerates those two files |
| `.github/workflows/` | CI |
| `AI-USAGE.md` | Which AI tools were used, and where they were wrong |
