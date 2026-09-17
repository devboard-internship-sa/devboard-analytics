# Analytics + Activity microservice

Analytics and activity tracking microservice for the DevBoard platform, built with FastAPI, MongoDB (raw event landing), PostgreSQL via async SQLAlchemy (computed reports), and Redis Streams (event ingestion).

---

## Requirements & setup

Follow these steps to set up and run the service locally on a new machine.

### 1. Prerequisites

- Python 3.12+
- PostgreSQL database running locally or via Docker
- MongoDB instance running locally or via Docker
- Redis instance running locally or via Docker

### 2. Create and activate a virtual environment

```bash
# Create virtual environment
python -m venv venv

# Activate on Linux / macOS
source venv/bin/activate

# Activate on Windows (CMD)
venv\Scripts\activate.bat

# Activate on Windows (PowerShell)
venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

---

## Environment configuration

### 1. Copy the environment file

```bash
cp .env.example .env
```

### 2. Update `.env`

Configure the required environment variables for the service, including the PostgreSQL connection string, MongoDB connection string, Redis connection string, the event stream key (`stream:events:core`), the consumer group name, and any other required configuration values.

---

## Database migrations

Ensure your PostgreSQL instance is running and the database specified in `DATABASE_URL` exists. MongoDB requires no migrations — collections are created on first write.

Apply all database migrations using Alembic:

```bash
alembic upgrade head
```

(Optional) If you modify SQLAlchemy models in the future, generate new migration scripts with:

```bash
alembic revision --autogenerate -m "describe changes"
```

Or these two if the ones above are not working:

```bash
python -m alembic revision --autogenerate -m "describe change"

python -m alembic upgrade head
```

---
## Running the Server & Workers

### 1. Running the server

Start the application with Uvicorn:

```bash
uvicorn app.main:app --reload --port 8005
```

Or:

```bash
python -m uvicorn app.main:app --reload --port 8005
```

The API will be accessible at `http://127.0.0.1:8005`.

Interactive API docs (Swagger UI) will be available at `http://127.0.0.1:8005/docs`.

---

### 2. Start the Redis Stream Consumer

Start the background worker that reads events from the Redis Stream and lands them in MongoDB:

```bash
py -m app.workers.ingest_worker
```

### 3. Start the Aggregation Worker

Start the background worker that reads newly landed MongoDB events and computes/updates the PostgreSQL report tables:

```bash
py -m app.workers.aggregation_worker
```

### 4. Start the Rollup Worker

Start the background job that computes and upserts the daily `daily_project_snapshot` row for each project from current ticket state and status-history deltas:

```bash
python -m app.workers.daily_scheduler_worker
```

### 5. Run database rebuild & historical replay

Executes a full disaster-recovery rebuild: truncates all computed PostgreSQL tables, resets the MongoDB progress checkpoint and replays all landing zone events from scratch in chronological order while reconstructing historical daily project snapshots:

```bash
python -m app.workers.rebuild_cli
```

---

## Monitor and manage the Redis Event Stream

Connect to the Redis container:

```bash
docker exec -it devboard-redis redis-cli
```

View all messages in the event stream:

```bash
XRANGE stream:events:core - +
```

Clear all messages from the stream:

```bash
XTRIM stream:events:core MAXLEN 0
```