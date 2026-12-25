# Security

JobHunt is made for one person on their own computer. This page says what is protected, how, and what is not.

## What is protected

| Risk | What is done |
| --- | --- |
| Someone on the network opens it | The server listens on `127.0.0.1` only |
| Another website uses it through your browser | Requests with a foreign `Origin`, a foreign `Host`, or marked cross-site are refused |
| A job advert contains a script | Adverts are shown as text. Links must be `http` or `https`. A content security policy blocks other scripts |
| A job advert gives orders to the AI model | The model has no tools and cannot change anything. Rules decide facts, and its sentences are checked before they are shown |
| An advert, CV or email is built to hang the program | Lengths are limited, and every reader is tested against hostile text |
| A file is not what it says it is | Uploads are checked by content, limited to 5 MB, and stored under a random name. Word files are also checked for their unpacked size |
| A request is enormous | Anything above 6 MB is refused |
| Keys leak | Keys are read from `.env`, which Git ignores. They are never sent to the browser, and are removed from the error log |
| Personal details go to an AI service | The default is a model on your computer. Anthropic is used only if you set `AI_PROVIDER=anthropic`, and your name, contact details and work authorisation are left out |
| An agent does something you did not want | Agents only propose. One function carries out your answer. Nothing applies, sends or contacts anyone |

## What is not protected

- **There is no login.** Anyone who can use your Windows account can use JobHunt. Do not make it reachable from other computers: read [DEPLOYMENT.md](DEPLOYMENT.md) first.
- **The database, uploads and backups are not encrypted.** They hold your profile and applications. Use the encryption of your system, such as BitLocker.
- **The API description at `/docs` loads its interface from `cdn.jsdelivr.net`.** Nothing else in JobHunt loads anything from the internet into the browser. Do not open `/docs` if you do not trust that address.
- **What you type into your summary and projects can reach a model.** If you put your phone number there, it is part of the text.

## Last review: 2026-12-25

- Every reader of outside text was timed on 20 kinds of hostile input. Three were slow, one of them for minutes, and were fixed. A test keeps it that way.
- `npm audit`: no known problems.
- `pip-audit`: one, `CVE-2026-137940` in Pillow, which has no fixed version yet. It needs a program that does arithmetic on images. JobHunt does not process images: Pillow is only installed because the PDF library needs it. Check again when Pillow has an update.

To repeat the review:

```
.venv\Scripts\python -m pip install pip-audit ruff
.venv\Scripts\python -m pip_audit
.venv\Scripts\python -m ruff check .
frontend\npmw audit
```
