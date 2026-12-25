"""The parts behind jobhunt.py. Each module does one job:

config    settings and file paths
net       HTTP requests with retries
text      cleaning up advert text
sources   turning each job board's reply into one common shape
rules     deciding what to hide, and reading what an advert says on sponsorship
register  looking employers up on the Home Office sponsor register
storage   the SQLite database
ai        scoring and cover letters with the Anthropic API
digest    the daily Markdown file and the email
"""
