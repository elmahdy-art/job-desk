---
name: track
description: Shows where every job of this person stands and what is due, and moves a job when something happened. Use it when they say "track", ask what is due or where a job stands, or tell you that they sent an application, heard back, got an interview or an offer, or want to close one.
---

# Track

The tracker is one plain file, and the desk is the only one that writes it. You tell the desk what happened, and you never apply or send anything yourself.

1. Run {{tracker}}. It shows what is due first, then every job with its row, where a job can go, and the mark of the file.
2. Tell them what needs them, soonest first. Then answer what they asked.
3. When something happened to a job, make sure you have the right row, and run one of these with the newest mark:
   - {{move}} with the row, where it goes, and the mark
   - {{applied}} with the row<<codex: , the employer in it>> and the mark, when they sent the application
   - {{due}} with the row and the mark, for what is due next and when. <<claude: Write `{"what": "...", "day": "24 December 2026"}` to `my_desk/from_claude.json` first, with the month as a word>><<codex: Write the month of the day as a word>>
   - {{back}} with the row and the mark, for a job that went in by mistake
4. A reason for closing, or where the proof is, goes into <<claude: `my_desk/from_claude.json` as `{"words": "..."}`. Then put `words` at the end of the command.>><<codex: the field `words`.>>
5. Read out what the desk answers. It says what is due next.

**An application counts only on their own word.** Run `applied` when they told you themselves that it is sent. A form they started is not sent, and neither is one they plan to send. When you are not sure, ask. <<claude: Claude Code asks them once more before the command runs>><<codex: Codex asks them once more before the tool runs>>, and that is meant to be so.

Whatever goes on a card, you can read. Say so before they give you something private to put there.
