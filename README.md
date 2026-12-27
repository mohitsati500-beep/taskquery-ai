# TaskQuery AI

A conversational SQLite task assistant powered by Groq, LangGraph, and Streamlit. Ask questions in plain language and inspect the SQL used to answer them.

## Features

- Streamlit chat interface with conversation history and a new-chat button
- Command-line mode for quick questions
- SQLite task table created automatically on first run
- SQL generation with retries when SQLite reports an error
- Expandable SQL query display in the chat interface
- In-memory conversation checkpoints

## Requirements

- Python 3.11 or newer
- A Groq API key

## Setup

Create and activate a virtual environment.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
~~~

On macOS or Linux, activate with `source .venv/bin/activate` and copy the example with `cp .env.example .env`.

Set `GROQ_API_KEY` in your local `.env` file.

## Run the app

~~~powershell
python -m streamlit run app.py
~~~

Open the address shown in the terminal, usually http://localhost:8501.

You can also use the command line.

~~~powershell
python app.py
python app.py "How many tasks are there?"
python app.py --check
~~~

The setup check connects to the local database and builds the agent without calling Groq.

## Try it with sample tasks

The app creates an empty `my_task.db` beside `app.py`. To add the optional fictional examples once, run the setup check and then execute the included SQL.

~~~powershell
python app.py --check
python -c "import sqlite3, pathlib; sqlite3.connect('my_task.db').executescript(pathlib.Path('seed.sql').read_text(encoding='utf-8'))"
~~~

Try asking “How many tasks are pending?” or “Show completed tasks.”

## Database

The `tasks` table contains `id`, `title`, `description`, `status`, and `created_at`. Status values are `pending`, `in_progress`, and `completed`.

The agent generates SQL and executes it against the local database. Use a copy of the database when experimenting. Questions, schema information, and query results are sent to Groq to generate responses.

Conversation memory is held in process and resets when the app restarts or a new chat begins.

## Project files

- `app.py` — SQL agent, Streamlit interface, and CLI
- `requirements.txt` — Python dependencies
- `.env.example` — environment variable template
- `seed.sql` — optional sample tasks

## License

MIT. See [LICENSE](LICENSE).
