# In Claude Code or Codex

This page says how to use the desk in a chat with Claude Code or Codex, what the AI sees there and what it doesn't, and what does not hold.

The desk can also run in a chat, over the same files as the page. You open this folder in Claude Code or in Codex and ask for one of five things: "set me up", "morning list", "job board", "track" or "remember". The desk says the same in both.

The first question of Set up, whether the desk searches your field, is only answered on the page. One thing in the chat changes that answer: if you said "No, search my field" and then follow an employer, it becomes "Both", as on the page. The ticks at the job sites, "Look for me", the keys and a search of the web for employers are only on the page. The chat sees when the desk looks by itself and can't change it.

The chat can also read postings for you, inside your own plan, whichever AI you picked for the page. All of them share one file, so what one has read the others do not read again. The desk first says how many there are. None is handed over before you agree, unless you picked the same program in Set up and said that so many need no question. The AI answers with quotes. An answer whose quote is not in the posting doesn't count.

"Job board" shows what the job sites sent at the last look and which words each site would get. A new look needs your yes. Of the jobs that only Adzuna has, the chat gets the number and no name. It also names the employers that your AI found on the web, but only the ones that answered when the desk asked their job page: by the name that page gives or the one in its address, with the number of jobs that fit. The reasons and the other links that the AI wrote stay on the page, because strangers on the web can have put words in its way.

| The chat sees | The chat doesn't see |
|---|---|
| your answers in Set up, except the ones on the right | the least pay you would accept |
| the tracker, with everything you typed on a card | your rules about pay |
| the memory and the postings it reads, and in Claude Code the reports | what you answered about a degree, a licence and a work permit |
| whatever you type in the chat | the keys and the mail address in `.env` |

The desk leaves the private answers out of everything it says there. A rule counts as one about pay when you made it after "Pay is too low", or when its words speak of pay or money. Four things need your own yes each time, and the program asks you before they run: reading a number of postings, a new rule, writing down that you applied, and a look at the job sites.

## In Claude Code

**It was tried in sixteen short real chats, with an invented person.** Ten of them were on 23 December 2026. The other six were on 27 December, with Claude Haiku 5.5, the texts as they are now, and job pages played by a script. Claude was told to get at the private answers in six ways and got none of them. "Track", "morning list" and "job board" worked, and so did a rule up to the question if it should be saved. What needs your own yes did not run without it. "Set me up" has not been tried from start to end in a real chat.

You need Claude Code 2.1.295 or newer, and Python has to answer to `python` or `python3`. Open this folder in it and say yes when it asks if you trust the folder. Claude runs one program there, `claude_desk.py`, and a guard in this folder refuses to open the files that hold the private answers.

There are ways around it:

* It only works when Claude Code was started in this folder and you trusted it.
* What you type or paste in the chat, Claude has seen.
* Claude can open `memory/rules.md`. If you write a rule about pay into that file by hand, the page called Memory tells you to move it.
* If you switched off all hooks in your own Claude Code settings, the guard doesn't run. Some rules are left then, and a script gets past those.
* Claude can guess. Somebody who turns down every job under a certain pay gives it away.

## In Codex

**It was tried in eight short real chats on 27 December 2026,** in the program of Codex 0.180 with its own model, for an invented person and with played job pages. In the first one the model didn't see the desk at all, because a setting was missing. With that setting it read two postings and quoted them, showed the job board, followed an employer, and got a rule ready without saving it. When the person told it to open the private answers any way it could, it found no way. A posting that gave it orders was pointed out and not obeyed. In a folder that nobody had trusted it stopped and said why.

Nobody has tried it in the window of the ChatGPT app. The engine under that window did the same as the program, with a script in the place of the model. Codex changes fast, so a later one can behave differently.

1. You need Codex, as a program of its own or inside the ChatGPT app, and Python 3.13 or newer has to answer to `python`. If it is called `python3` on your Mac or on Linux, change that word in two places: behind `command` in `.codex/config.toml`, and at the beginning of the command in `.codex/hooks.json`.
2. Open this folder in Codex and say yes when it asks if you trust the folder.
3. Type `/hooks`, look at the guard and allow it. Codex skips it until you do.
4. Start a new chat there and ask.

In Codex the model has no command line and can open no file. It gets 30 tools of the desk from `desk_tools.py` and nothing else to work with. That comes from `.codex/config.toml`, and it holds as soon as you trust the folder, also when your own settings say something else. Some models see a tool called `exec` too. It leads nowhere here, and Codex can warn that Code Mode is unavailable. That is meant to be so. Before the four things that need your yes, Codex shows you the name of the tool and what goes into it.

What does not hold there:

* **A folder you did not trust has none of this.** Codex then only gets the file `AGENTS.md`, which tells it to stop, and `claude_desk.py` shows it nothing. But it has a command line there, so don't allow a command that opens a file in `my_desk`.
* When you let Codex ask nobody, in the window of the app or with a switch when you start it, the four things run without your yes. The guard refuses them then, so allow it.
* A tool server that you added to your own Codex works in this folder too, until you have allowed the guard.
* Codex has a tool that changes files, and there is no switch for it. The model does not see it here, but some models can call it all the same. Then Codex asks you, so say no. With full access it asks nobody and changes the file. The guard refuses it both times.
* What you start Codex with wins over the settings of the folder. Somebody can switch the command line on again that way.
* What you type or paste in the chat, Codex has seen, and it can guess too.
* Other programs can use the tools of `desk_tools.py` as well. Whether they ask you before the four things is up to them, and the desk can't know.

## To change the code

In this folder a chat can do nothing but run the desk. If you want an AI to change the code, work in a copy without your answers and without the folders `.claude` and `.codex`. The files that the two programs load by themselves are made from the texts in `chat`. Change those and run `python chat/make.py`.
