# Reading emails

## What works now

On the Applications page, **Read an email** takes the text of an email, or a saved `.eml` file pasted as text. `backend/services/mail.py` works out:

- what it is: application received, assessment, interview invitation, offer or rejection
- the sentence that decided it
- which of your applications it is about, by employer and job title
- the date and time of an interview or a test

You then see a suggestion, and nothing changes until you press the button. The email is not stored and not sent anywhere, and no model is used. An application is never moved to an earlier stage.

## How Gmail could be added

Nothing in JobHunt connects to Gmail today. If it is added, this is the plan:

1. **A new class that implements `MailSource`** and returns the same `Message` objects. Everything after that point stays as it is.
2. **The official Gmail API with one permission:** `gmail.readonly`. JobHunt would not be able to send, delete or change anything, even by mistake.
3. **You create the Google Cloud project and the OAuth client yourself.** The client file and the token stay in `data/`, which Git ignores. They would never be in the database or in a backup.
4. **A narrow search**, such as messages of the last 14 days that name an employer you applied to, and not the whole mailbox.
5. **An agent that proposes.** It would use the existing approvals: "This looks like a rejection from Acme. Update the application?" Only the suggestion is stored, with the deciding sentence, and not the email.
6. **Switched off by default**, with a button that disconnects and deletes the token.

Google asks apps that read mail and are offered to the public for a security review. For personal use, a project in testing mode with your own address as the test user is enough, but Google then asks you to sign in again every week.
