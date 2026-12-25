---
name: remember
description: Adds to this person's memory pages and searches them. Use it when they say "remember", ask what they noted about an employer, want a rule for the list, or want to pause a rule or take one away.
---

# Remember

The memory is plain text pages that the desk keeps. You add to them and search them through the desk.

**To find something,** run `python claude_desk.py find` with one to three words behind it. For words with other letters or signs in them, write `{"words": "..."}` to `my_desk/from_claude.json` and run it without words. Every word has to be in the line, so try one word when nothing comes back. `python claude_desk.py memory` shows all of it. Quote what you find and say which page it is on. When nothing is there, say so.

**To note something,** decide with them what kind it is:

- About an employer: write `{"employer": "...", "words": "..."}` to `my_desk/from_claude.json` and run `python claude_desk.py note`. An employer gets a page when one of their jobs goes into the tracker.
- About themselves: the same without the employer.
- Something the list should follow from now on is a rule, see below.

**For a rule,** write `{"rule": "..."}` to `my_desk/from_claude.json` and run `python claude_desk.py rule`. It says what the desk makes of the words and what the rule would do right now, and saves nothing. Read that to them. When they say yes, write the same words again and run `python claude_desk.py add-rule` with the mark. Claude Code asks them before it runs, and that is the yes. Keep their own words. A few sentences the desk follows by itself, and any other rule you go by when you read postings.

`python claude_desk.py pause`, `use` and `drop` take the number of a rule and the mark, both from `memory`. Pausing is easier to undo than dropping, so offer it first.

Rules about pay are not for this chat, and the desk refuses them here. Point them to the page called Today.

You can read everything in the memory. Say so before they give you something private to note.
