# Roombook

Roombook is a small meeting-room booking service. It has a JSON API and a
single-page web UI for creating rooms, booking them, finding rooms that are
free for a given time and size, and cancelling bookings. Double-bookings are
rejected. Data is stored in a local SQLite file.

## Requirements

- Python 3.12

## Install

With venv and pip:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e '.[test]'
```

Or with [uv](https://docs.astral.sh/uv/):

```bash
uv venv && . .venv/bin/activate && uv pip install -e '.[test]'
```

## Start

```bash
python -m roombook
```

Then open <http://127.0.0.1:8000/>.

| Option   | Default         | Meaning                    |
|----------|-----------------|----------------------------|
| `--host` | `127.0.0.1`     | Interface to bind          |
| `--port` | `8000`          | Port to listen on          |
| `--db`   | `roombook.db`   | SQLite database file path  |

**Security:** by default Roombook binds to `127.0.0.1` only, so it is reachable
just from the local machine. It has **no login or authentication**: anyone who
can reach it can create rooms and book or cancel anything. Only expose it with
`--host` (for example `--host 0.0.0.0`) on a trusted network.

## API

| Method   | Path                          | Description                                                        |
|----------|-------------------------------|--------------------------------------------------------------------|
| `GET`    | `/health`                     | Health check                                                       |
| `POST`   | `/api/rooms`                  | Create a room (`name`, `capacity`)                                 |
| `GET`    | `/api/rooms`                  | List rooms                                                         |
| `POST`   | `/api/bookings`               | Create a booking (`room_id`, `title`, `organiser`, `attendees`, `start`, `end`) |
| `GET`    | `/api/bookings`               | List bookings; optional `room_id` and `date` (`YYYY-MM-DD`) filters |
| `DELETE` | `/api/bookings/{id}`          | Cancel (delete) a booking; returns 204                             |
| `GET`    | `/api/availability`           | Rooms free for `start` and `end` with at least `capacity` (default 1) seats |

Errors are returned as JSON. Overlapping bookings are rejected with a conflict
response; unknown rooms or bookings return 404; invalid input returns 422.

## Dates and times

- Input: ISO 8601 date-times **with a time zone**, e.g.
  `2026-03-01T09:00:00+00:00` or `2026-03-01T10:00:00+01:00`. Values without a
  time zone are rejected.
- Output: always UTC, written with a `Z` suffix, e.g. `2026-03-01T09:00:00Z`.

## Tests

```bash
pytest
```

## Privacy

Roombook processes personal data under UK GDPR, limited to what is needed:

- The only personal data stored is the **organiser name** and the booking
  **purpose** (title).
- Lawful basis: legitimate interest (running shared meeting rooms).
- Retention: a booking is kept until it is cancelled.
- Cancelling a booking deletes it, including the organiser name and purpose.
