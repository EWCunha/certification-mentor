# Certification mentor

A practice exam for Anthropic's Claude Certified Architect – Foundations (CCAR-F). It retrieves study material from a Postgres database and asks one multiple-choice question at a time.

Requires Python 3.14 or newer, and Postgres with the `pgvector` extension.

## Environment

Create a `.env` file in the project root:

```
OPENAI_API_KEY=your-openai-api-key
DATABASE_USER=your-database-user
DATABASE_PASSWORD=your-database-password
DATABASE_HOST=your-database-host
DATABASE_PORT=your-database-port
DATABASE_NAME=your-database-name
```

`OPENAI_API_KEY` is sent to the OpenAI API. The `DATABASE_*` variables are the Postgres connection.

Start the database before the app:

```bash
docker run -it \
    --name mentor \
    -e POSTGRES_USER=${DATABASE_USER} \
    -e POSTGRES_PASSWORD=${DATABASE_PASSWORD} \
    -e POSTGRES_DB=${DATABASE_NAME} \
    -v pgvector_data:/var/lib/postgresql/data \
    -p ${DATABASE_PORT}:${DATABASE_PORT} \
    pgvector/pgvector:pg17
```

If the container already exists, start it with `docker start -ai mentor`.

## Configuration

Settings live in `src/config/config.json`.

`logging.level` is a number: `0` debug, `1` info, `2` warning, `3` error, `4` critical.

`ingestion` controls the first load. `enabled` turns the crawl on. `timeout` is the page fetch limit in seconds. `sources_path` is the list of pages to fetch. `memory.type` selects the store (`vector_db` writes embeddings to Postgres). `memory.embedding_model` is the sentence-transformers model used for those embeddings. `memory.url` is the Postgres URL; `{user}`, `{password}`, `{host}`, `{port}`, and `{db_name}` are filled from the `.env` file.

`model.generation` is the chat model for the exam and for generated questions. `model.evaluation` is the chat model that grades those questions.

`categories` is the exam blueprint. Each entry has a `tag` (the value stored on each document and used to filter search), a `description`, a `weight`, and `amount_of_questions`.

## Run with uv

```bash
uv sync
```

## Run with pip

```bash
python -m venv .venv
source .venv/bin/activate
pip install .
```

## Start the exam

The first start crawls the pages in `sources_path`, creates the `pgvector` extension and the `documents` table, stores the pages, and sets `ingestion.enabled` to `false`. Later starts skip that step. They expect the table and rows to already be in Postgres, and they do not create them again. A later start against an empty database gets past startup and fails on the first search. Set `ingestion.enabled` back to `true` to load the pages again.

With uv:

```bash
uv run exam
```

With pip, from the activated virtual environment:

```bash
exam
```

`--log-level` overrides `logging.level` for this run (`0` through `4`). `--ingest` crawls before the exam. `--no-ingest` skips the crawl. Those two flags cannot be used together. `--ingest-timeout` is the page fetch limit in seconds. `--memory-type` is `runtime`, `persistent`, or `vector_db`. `runtime` always crawls and cannot be combined with `--no-ingest`. `--ingest-success-threshold` is a fraction above `0` and at most `1`; the crawl stops when fewer pages than that succeed. `--model` replaces `model.generation` for this run. `--overwrite` writes the flags you passed into `config.json`. Without it, they apply to this run only.

At each question, type the letter of the choice. Type `end` or `stop` to stop the exam before the final question.

## Ingest

Loads the pages in `sources_path` using `src/config/config.json`. This command takes no flags.

With uv:

```bash
uv run ingest
```

With pip, from the activated virtual environment:

```bash
ingest
```

## Load the eval question bank

Fetches the question bank and stores it in the eval database. This command takes no flags. Run it before `eval-search` or `eval-rag`.

With uv:

```bash
uv run eval-ingestion
```

With pip, from the activated virtual environment:

```bash
eval-ingestion
```

## Evaluate search

Scores retrieval against the stored questions. `--memory-type` is `runtime`, `persistent`, or `vector_db` (default `vector_db`). `runtime` crawls before scoring. `--max-results` is how many documents are retrieved per question (default `5`).

With uv:

```bash
uv run eval-search --memory-type vector_db --max-results 5
```

With pip, from the activated virtual environment:

```bash
eval-search --memory-type vector_db --max-results 5
```

## Evaluate answers

Generates answers and scores them. `--memory-type` is `runtime`, `persistent`, or `vector_db` (default `vector_db`). `runtime` crawls before scoring. `--max-questions-to-evaluate` is how many questions to score (default `30`). `--model` replaces `model.generation` for the generated questions. The judge stays on `model.evaluation`.

With uv:

```bash
uv run eval-rag --memory-type vector_db --max-questions-to-evaluate 30 --model gpt-5.4-mini
```

With pip, from the activated virtual environment:

```bash
eval-rag --memory-type vector_db --max-questions-to-evaluate 30 --model gpt-5.4-mini
```
