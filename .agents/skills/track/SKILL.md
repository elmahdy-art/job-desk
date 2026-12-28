---
name: track
description: Shows where every job of this person stands and what is due, and moves a job when something happened. Use it when they say "track", ask what is due or where a job stands, or tell you that they sent an application, heard back, got an interview or an offer, or want to close one.
---

# Track

The tracker is one plain file, and the desk is the only one that writes it. You tell the desk what happened, and you never apply or send anything yourself.

1. Run the tool `tracker`. It shows what is due first, then every job with its row, where a job can go, and the mark of the file.
2. Tell them what needs them, soonest first. Then answer what they asked.
3. When something happened to a job, make sure you have the right row, and run one of these with the newest mark:
   - the tool `move` with the row, where it goes, and the mark
   - the tool `applied` with the row, the employer in it and the mark, when they sent the application
   - the tool `due` with the row and the mark, for what is due next and when. Write the month of the day as a word
   - the tool `back` with the row and the mark, for a job that went in by mistake
4. A reason for closing, or where the proof is, goes into the field `words`.
5. Read out what the desk answers. It says what is due next.

**An application counts only on their own word.** Run `applied` when they told you themselves that it is sent. A form they started is not sent, and neither is one they plan to send. When you are not sure, ask. Codex asks them once more before the tool runs, and that is meant to be so.

Whatever goes on a card, you can read. Say so before they give you something private to put there.
