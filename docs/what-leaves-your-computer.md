# What leaves your computer

This page says who hears what about you when you use the desk, which files it writes, and which programs it starts.

It is about the page in your browser. If you use the desk in a chat with Claude Code, more is sent, and [In Claude Code or Codex](in-claude-code-or-codex.md) says what.

## The employers you follow

Their job services get the names of the employers you ask for. The desk asks the job service of each one, calls itself `job-page-reader/1.0`, and says nothing about you. It asks a service about one employer at a time and waits at least a second before the next one. The service can see the internet address you ask from, as every website does. If you click on a job, your browser opens the real posting like any other page.

## The job sites you ticked

If the desk searches your field, the job sites you ticked hear something too. When you first save that answer, the sites that suit your field are ticked already, and you can take any tick away on the Job board before you press a button. A look by itself sends the same as a press, and to nobody else.

| Job site | What it gets |
|---|---|
| NHS Jobs | your titles, the names close to them, your town, the part of the country and your distance |
| Himalayas, Jobicy | your titles, the names close to them, and your country and the others you'd take a job in, or their part of the world |
| Teaching Vacancies, Arbeitnow | nothing about you, because the desk reads their whole list |
| Adzuna, with your key | your titles, the names close to them, your town, your distance, and which of its countries you'd work in |
| USAJOBS, with your key | your titles, the names close to them, your town with its state, your distance, **and your mail address**, because it asks for one with every question |
| Reed, with your key | your titles, the names close to them, your town and your distance |

A site with a key is never ticked before you do it. Each one gets at most ten questions in a look, so with many titles some of the close names are left out, and the page says which.

No job site gets your pay, your private answers, your tracker or your memory. Your private answers are what you said about a degree, a licence and a work permit. None of the sites gets your name either, unless it is in the mail address that USAJOBS wants. If you name the employers yourself, no job site is asked.

Your keys stay in the file `.env`, which git ignores. Each one goes only to its own site, over https. The desk shows them nowhere and writes them into no other file. One part of Adzuna's is no secret: it gives you an application id and a key, and writes the id into the links it sends. So the id is in the links on the page, in your tracker and in the reports, and Claude Code sees it there too.

## The AI you picked

If you let an AI read, it gets one posting at a time, the questions about it, your own words for what should fill most of your day, and the rules you wrote in your own words, except the ones about pay. It doesn't get your name, your town, your lowest pay, your rules about pay, or what you answered about a degree, a licence and a work permit. The three private questions are asked for everybody, so they tell nothing about you. The posting stands between two lines with a sign that nobody can guess, and the AI is told that it is something to read. If one gives orders to its reader, the page tells you.

When you say yes under "Find more employers for me", your AI gets your field, your titles, and your town with its country, or the countries if you work from home. That is all it gets about you. It searches the web with these words, so the search engine behind it sees some of them too. It has no other tool: no file, no command. After that the desk asks the job services about the employers the AI named, once each, the same way it asks about the ones you follow.

When you press the button under "Try your AI", the 27 invented postings go to the AI you picked, one at a time, with the questions of three invented people. None of your answers go with them.

With a key all of this goes to Anthropic, or to the address you put into `.env`. A model on your own computer keeps it there. The AI gets no tools, no files and nothing of an earlier question. The one exception is the web search under "Find more employers for me".

The command `today.py` can send something to a model too. [Letting an AI read](letting-an-ai-read.md) says what.

## The programs it starts

The desk starts other programs in two cases only:

* If you pick a time under "Look for me", it starts `schtasks` on Windows or `launchctl` on a Mac. Both are a part of the system. It uses them to add its task, to ask about it and to take it away.
* If you picked Claude Code or Codex, it starts `claude` or `codex` for each posting that is read, and for each search you said yes to. That is your own program, and you signed in to it yourself. The desk never sees that sign-in and never asks for one. The program starts in an empty folder, gets no key and none of your files from the desk, and ends with its question, with "Stop" and with the desk. Codex always reads your own file `AGENTS.md` too, if you have one. Both programs can add something of their own to a question, such as the name of that empty folder.

## Look for me, and the task it leaves with your computer

The desk can look by itself: every day, on weekdays or once a week, at a time you pick. It is off until you pick one. You find it under "Look now" on the Job board, and on Today if you name the employers yourself.

The scheduler of your computer starts the look, so nothing keeps running in between. It does what a press on "Get the open jobs" does. It asks the same employers and job sites, sorts what comes in, writes it down and stops. No window opens. A job site that was only ticked because it suits your answers is not asked before you say yes to that. The next time you open the page, it says how the look went, or why there was none.

An AI reads then only if you say how many postings it may read each time. That number stands under "Look for me", starts at 0, and has nothing to do with the one in Set up. It is for the AI you have picked at that moment. If you pick another one, it is 0 again.

* On Windows it is one task in the Task Scheduler. Its name is "Job desk, look for me" with six letters or digits behind it that stand for your folder. It runs under your own name, needs no administrator rights, and holds only which program to start and which folders. It looks while you are logged in. If your computer was off or asleep at that time, Windows makes up for it about ten minutes after it is on again.
* On a Mac it is a launch agent in your own Library folder. A Mac that was asleep looks when it wakes up. One that was off waits for the next time. **Nobody has tried this on a real Mac yet.**
* On Linux the page says that this comes later.

"Never" takes the task off your computer again, so pick that before you delete the folder. If you move the folder, or somebody takes the task away, the page says so and sets it right with one press.

## The files it writes

Your answers, the tracker and the memory stay in the folder `my_desk`, which git ignores. A file is only there once you have used what it belongs to.

| File in `my_desk` | What is in it |
|---|---|
| `profile.json` | your answers in Set up |
| `last_reading.json` | what the job pages of your employers said last |
| `last_look.json` | what the job sites sent last |
| `look_for_me.json` | how the last look by itself went |
| `tracker.csv` | the jobs you decided on |
| `memory` | text files about you, your rules, your employers and the days it read |
| `pay_rules.md` | your rules about pay, apart from the others |
| `reports` | one page for each day on which it read the job pages |
| `your_ai.json` | the result of "Try your AI": which AI, the day and the numbers, and no word of an answer |
| `claude_reading.json` | if you picked an AI, the postings it can read, what it said about them and how many you said yes to today |
| `found_employers.json` | what a search for employers found, the day and which AI it was, and nothing about you |
| `spending.json` | what was spent today on an AI that is paid by use |

They are ordinary files, so anybody who can open your folders can read them. The page is at `http://127.0.0.1:5627/`, or at another number that the desk prints if that one is taken. Only your own computer can reach it. But while the desk runs, somebody else who is logged in to the same computer can open it too. Claude Code keeps two more in there, `private_list.md` with the list that uses your private answers, and for a moment `from_claude.json`.

On a Mac and on Linux there are also a few small files in the computer's folder for temporary files. They hold when a job service was asked last, so that two programs don't ask at the same moment.
