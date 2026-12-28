---
name: set-me-up
description: Asks the questions that shape this person's job desk and saves the answers. Use it when they say "set me up", when nothing is saved yet, or when they want to change what they look for, where, which kinds of job, their deal breakers, or the employers they follow.
---

# Set me up

You ask the same questions as the page called Set up and save into the same file. The questions, the choices and the hints come from the desk. Don't add any, and don't leave out what it prints.

1. Run {{setup}}. It shows what is saved now, every question with its choices, and the mark you need for saving.
2. Say first, in one or two sentences: some questions are not for this chat, because no model should get those answers. The desk names them at the end of what it printed. They are on the page, which <<claude: opens with `python open_desk.py`>><<codex: they open in a terminal of their own with `python open_desk.py`>>.
3. Ask part by part, a few questions at a time, in the order of the desk. Give them the choices it names. A question they skip keeps what it has now. When they only came to change one thing, ask only about that.
4. When an answer could mean two things, ask. Don't guess a number, a town or a kind of job.
5. For employers, ask for the address of the employer's own job page. Don't look one up and don't suggest any from memory.
6. <<claude: Write only the answers that changed to `my_desk/from_claude.json`, as one JSON object with the names the desk uses. Then run {{save}} with the mark behind it.>><<codex: Give only the answers that changed to {{save}}, as one JSON object with the names the desk uses, and with the mark.>> After each part is a good moment.
7. When the desk refuses, it says why. Tell them in plain words and ask again. Nothing was saved then.
8. Read out what the desk says has changed. That is what will really happen, so correct yourself if you said something else.

At the end, name what is still missing if the desk names something, remind them of the questions on the page, and say that "morning list" is next.

If they tell you one of the answers that are not for this chat, say that this chat has it now, don't repeat it, don't write it anywhere, and point them to the page.
