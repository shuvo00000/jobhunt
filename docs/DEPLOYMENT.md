# Deployment

## On your own computer

This is what JobHunt is made for. `setup.cmd` installs it, and `start-jobhunt.cmd` runs it in the background. The [README](../README.md) has the details.

- **Update:** make a backup in Settings, close JobHunt, get the new version, run `setup.cmd`, and start it again. The database is copied and upgraded by itself.
- **Move to another computer:** make a backup in Settings and download it, install JobHunt there, and run `python -m backend.restore` with the file. Copy `.env` yourself, because backups do not hold keys.

| Setting | Meaning |
| --- | --- |
| `JOBHUNT_DB` | Where the database is. Uploads and backups go into a `data` folder next to it |
| `--port` | Another port than 8000 |

## On a server

**Do not do this with the current version.** It has no login, so whoever reaches it can read and change everything. These are the steps that are missing, in order:

1. **Accounts.** See [MULTI_USER.md](MULTI_USER.md). Even for one person, a login is needed.
2. **HTTPS**, from a reverse proxy such as Caddy. `backend/security.py` has the list of allowed hosts, which would become a setting.
3. **PostgreSQL**, once there is more than one user. The models and migrations are plain SQLAlchemy. `jobhunt_core/storage.py` uses `sqlite3` directly and has to be ported, together with the backups.
4. **A separate worker.** The agents and the scheduler run in the web process, which is right for one process and wrong for several. `Orchestrator.work_once` already claims a run in the database, so it can move into its own process.
5. **An AI service**, because a server without a graphics card is too slow for a local model. `backend/ai/providers.py` is the only place that changes.
6. **The rules of the job boards.** The free Adzuna and Reed keys are for your own use. Offering their adverts to others needs their agreement.
7. **Data protection.** With other people's CVs you are responsible for them under UK GDPR: a privacy notice, a way to delete an account, and limits on how long data is kept.
