"""The `lda` command. Run `lda --help` to see everything."""

import json
import secrets
import threading
from pathlib import Path

import typer

from assistant.config.settings import load_settings

app = typer.Typer(help="Local Desktop Assistant", no_args_is_help=True)
token_app = typer.Typer(help="API token")
knowledge_app = typer.Typer(help="Document index")
app.add_typer(token_app, name="token")
app.add_typer(knowledge_app, name="knowledge")


def _container():
    from assistant.container import Container

    return Container(load_settings())


def _print(data) -> None:
    typer.echo(json.dumps(data, indent=2, default=str))


@app.command()
def init(data_dir: Path = typer.Option(None, "--data-dir", "-d")):
    """Create the data folder and the database."""
    from assistant.container import Container

    settings = load_settings(**({"data_dir": data_dir} if data_dir else {}))
    Container(settings)
    typer.echo(f"Ready: {settings.db_path}")


@token_app.command("generate")
def token_generate():
    """Print a new random API token. Put it in .env as LDA_API_TOKEN."""
    typer.echo(secrets.token_urlsafe(32))


@app.command()
def health():
    """Check database, key and token."""
    c = _container()
    _print({"database": str(c.settings.db_path), "api_token_set": bool(c.settings.api_token),
            "llm_key_set": bool(c.settings.anthropic_api_key)})


@app.command()
def serve():
    """Start the API on 127.0.0.1, with a background worker."""
    import uvicorn

    from assistant.api.app import create_app
    from assistant.jobs.worker import run_forever
    from assistant.observability.logging import setup_logging

    setup_logging()
    c = _container()
    stop = threading.Event()
    threading.Thread(target=run_forever, args=(c, stop), daemon=True).start()
    try:
        uvicorn.run(create_app(c), host=c.settings.host, port=c.settings.port)
    finally:
        stop.set()


@app.command()
def worker(once: bool = typer.Option(False, help="Run queued jobs, then exit")):
    """Run background jobs without the API."""
    from assistant.jobs.worker import run_forever, run_once

    c = _container()
    if once:
        count = 0
        while run_once(c):
            count += 1
        typer.echo(f"Ran {count} job(s)")
    else:
        run_forever(c, threading.Event())


@app.command()
def jobs(status: str = typer.Option(None)):
    """List jobs."""
    _print(_container().jobs.all(status))


@knowledge_app.command("index")
def knowledge_index(workspace: str, folder: str = ""):
    """Index a workspace now (not as a job)."""
    _print(_container().indexer.index(workspace, folder))


@knowledge_app.command("search")
def knowledge_search(query: str, k: int = 5):
    """Search indexed documents."""
    for hit in _container().retriever.search(query, k):
        typer.echo(f"[{hit['source']}] {hit['path']} (score {hit['score']})\n    {hit['text'][:160]!r}")


@app.command("eval")
def eval_retrieval(dataset: Path, k: int = 5):
    """Score search quality on a JSON dataset of {query, expected}."""
    from assistant.evaluation.retrieval_eval import evaluate, load_dataset

    result = evaluate(_container().retriever, load_dataset(dataset), k)
    typer.echo(f"hit@{k}: {result['hit_at_k']}  MRR: {result['mrr']}  ({result['cases']} cases)")


@app.command()
def ask(message: str, assistant: str = typer.Option(None, help="Skip routing and use this assistant")):
    """Ask the assistant something from the terminal."""
    from assistant.agents.supervisor import ask as supervisor_ask

    c = _container()
    if assistant:
        typer.echo(c.runner.run(c.agents.get(assistant), message).reply)
    else:
        typer.echo(supervisor_ask(c, message)["reply"])


if __name__ == "__main__":
    app()
