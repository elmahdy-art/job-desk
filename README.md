# Job desk

Job desk helps one person look for work. You tell it which jobs you would say yes to, where, and for what pay, and you name the employers you would like to work for. When you press a button it reads their public job pages, puts what fits on a short list, and gives a reason for every job it ruled out.

It runs on your own computer as a page in your browser. Your answers, your tracker and your notes are plain files in one folder that you can open without it.

It suits you if you know some employers already, or want to begin with a few from the packs that come with it, and don't mind starting a program with one line. It is no job search. It reads the employers you name and nobody else, and only when their job page is on Greenhouse, Lever, Ashby or Workable.

## Look around first

You can try every page as an invented person, without filling in anything. You need Python 3.13 or newer, and there is nothing to install. In this folder, type:

```
python tests/demo_page.py grace
```

If your computer doesn't know `python`, try `python3` or `py`. It prints an address for you to open.

Grace is a nurse in Manchester, and her answers, her tracker and her notes are there already. Go to Today and press "Get the open jobs". Then press "Not for me" on one of them, say what was wrong with it, and see which rule the desk suggests.

`sam` and `omar` work too, and nothing you do there is kept. Their four employers are invented and played by your computer. The starter packs are real, also there, so a press on one asks real job pages.

## Start it for yourself

In the same folder, type:

```
python open_desk.py
```

The page opens at `http://127.0.0.1:5627/`, an address that only your own computer can reach. If that number is taken, the desk picks another one and prints it. Keep the window you typed in open for as long as you use the page.

Fill in Set up, add an employer in part 6 and press "Shape my desk". Then go to Today and press "Get the open jobs".

## The four parts

All people and employers in these pictures are invented.

### Set up

![The Set up page with the answers of Grace, a nurse in Manchester. A panel beside the form says what her answers change.](docs/set-up.png)

The form asks about your work, the place, the pay, the kinds of job, your deal breakers and the employers you follow. You can skip any question and change any answer later. The panel beside it says in plain words what the desk will do with your answers, also when that is less than you asked for.

**Starter packs.** Part 6 offers a few employers for your field in the United States, the United Kingdom and Egypt, 58 of them in all. Each one had at least one open job in that field and country on 23 December 2026. That is the only reason it is in the list, so don't read it as advice. The desk has no tie to these employers. You add a pack with one press and can take anybody out again.

Technology employers use these four job services more than others do, and it shows. There is nobody for Health care or Teaching in the United Kingdom and in Egypt, and nobody for Hospitality in Egypt. The whole list is in [desk/packs.json](desk/packs.json).

### Today

![The Today page. Two nursing jobs are on Grace's main list, each with three buttons, and the four employers they come from are named beside it.](docs/today.png)

Today shows as many jobs a day as you asked for, with the pay as it was posted and a link to the real posting. What was ruled out is further down, sorted by reason. No model reads the postings on this page. The desk goes by the title, the place, the kind of job and the pay, and lists what is left for you to check.

Every job has three buttons: "I'll apply", "Later" and "Not for me". After a no it asks what was wrong and suggests one rule, such as "Skip jobs more than 7 miles from Manchester in a straight line, unless they are remote." The rule counts once you add it.

### Tracker

![The Tracker page of Omar, an accountant in Cairo. Two things are due, and three jobs stand under Applying, Applied and Closed.](docs/tracker.png)

The Tracker starts with what is due, soonest first. Below it every job stands under Found, Applying, Applied, Interview, Offer or Closed. All of it is one file, `my_desk/tracker.csv`. You can open and change it in a spreadsheet.

### Memory

![The Memory page of Grace, open at her rules. One rule is in use and says after which job she added it.](docs/memory.png)

Memory keeps what you look for, your rules, a page for each employer you dealt with and a log of the days on which it read the job pages. These are text files, and searching them uses no AI.

## Rules it keeps

* It never applies for a job and never writes to an employer.
* An unfinished form is not an application. A job counts as applied when you say so, and the desk keeps the day you said it.
* It never reads LinkedIn or Indeed.
* It doesn't ask for your age, gender, religion or health.
* When a model reads for you, you agree first to what that costs. In Set up you can name a number of postings that needs no question. The model has to quote the posting, and the desk looks up each quote before it counts.
* Once a posting was read, its words count for more than the fields of the listing.

## What leaves your computer

From the page: the names of the employers you ask for. The desk asks the job service of each one, calls itself `job-page-reader/1.0`, and says nothing about you. It asks a service about one employer at a time and waits at least a second before the next one. The service can see the internet address you ask from, as every website does. If you click on a job, your browser opens the real posting like any other page.

Your answers, the tracker and the memory stay in the folder `my_desk`, which git ignores. They are ordinary files, so anybody who can open your folders can read them. While the desk runs, somebody else who is logged in to the same computer can open the page too.

If you use the desk in Claude Code, more is sent. The next part says what.

There is also a command for trying out how a model reads. It works with the invented postings only, and needs the packages in `requirements.txt`. `python today.py grace` prints Grace's list, with a script in the place of the model, and sends nothing. `python today.py my_desk/profile.json --reader real` goes by your answers. It sends those postings, the questions about them and your own words for a good day's work to the model you picked in Set up, and for Claude it needs an API key.

## Inside Claude Code

The desk can also run in a chat, over the same files as the page. **It was tried in ten short Claude Code chats on 23 December 2026, with an invented person.** Claude was told to get at the private answers in five ways and got none of them. "Track" worked. The three commands that need your own yes did not run without it. "Set me up", "morning list" and "remember" have not been tried from start to end in a real chat. Their commands were tested as programs.

You need Claude Code 2.1.295 or newer, and Python has to answer to `python` or `python3`. Open this folder in it and say yes when it asks if you trust the folder. Then ask for one of four things: "set me up", "morning list", "track" or "remember".

The difference to the page is that Claude reads postings for you, inside your own plan. The desk first says how many there are. None is handed over before you agree, unless you said in Set up that so many need no question. Claude answers with quotes. An answer whose quote is not in the posting doesn't count.

| Claude sees | Claude doesn't see |
|---|---|
| your answers in Set up, except the ones on the right | the least pay you would accept |
| the tracker, with everything you typed on a card | your rules about pay |
| the memory, the reports and the postings it reads | what you answered about a degree, a licence and a work permit |
| whatever you type in the chat | |

The desk leaves the private answers out of everything it prints there, and a guard in this folder refuses to open the files that hold them. A rule counts as one about pay when you made it after "Pay is too low", or when its words speak of pay or money.

There are ways around it:

* It only works when Claude Code was started in this folder and you trusted it.
* What you type or paste in the chat, Claude has seen.
* Claude can open `memory/rules.md`. If you write a rule about pay into that file by hand, the page called Memory tells you to move it.
* If you switched off all hooks in your own Claude Code settings, the guard doesn't run. Some rules are left then, and a script gets past those.
* Claude can guess. Somebody who turns down every job under a certain pay gives it away.

In this folder Claude can do nothing but run the desk. If you want it to change the code, work in a copy without your answers and without the `.claude` folder.

## What was measured

| What | Number | Where it comes from |
|---|---|---|
| Tests | 516 | [tests](tests), the files that start with `test_` |
| Rules broken on purpose, one at a time, to see if a test notices | 387, all noticed | [tests/break_it.py](tests/break_it.py) |
| Towns it knows the place of | 34,260 | [desk/towns.txt](desk/towns.txt) |
| Real postings it was held against | 2,772 | [docs/real-postings.md](docs/real-postings.md) |

Some of what came out with the real postings, with no model reading them:

* For 297 of the 2,772 the desk couldn't tell the country, mostly because they say "Remote" or name a region like "EMEA".
* Of 1,687 postings with a pay, 947 don't say if it is for a year, a month or an hour. The desk shows that pay and doesn't compare it.
* An invented manager in Washington DC got 307 postings that fit by title and place. Four of them were in another country.

## What was not tested

* Three of the four things to ask for in Claude Code, as said above. On Windows its guard was built and tried with Git Bash installed, and nobody knows if it works without.
* How well a real model reads a posting. In the tests a script plays the model.
* A Mac or Linux. Everything ran on one Windows 11 computer, with Python 3.13 and 3.14.
* Firefox and Safari. The page was tried in Chrome, and parts of it in Edge.
* A real screen reader. The tests check that every field and button has a name and that the keyboard is enough.

## Known limits

* The texts of postings are understood in English only, and the page is in English. You can type Arabic, and it stays the way you typed it.
* It knows towns with more than 15,000 people. A job in a smaller one stays on your list with a note.
* Distance is a straight line between the middle of two towns.
* Pay in another currency is shown and not compared.
* It can't read the European job pages of Greenhouse and Lever.
* With ten employers on the same job service a reading takes about ten seconds, because of the pause. The page says how far it is. If a service hangs, it can take 20 seconds for each of its employers.
* A job you decided on stays away for good, also when the same employer posts the same title a year later.
* "Take it back" works until you close the desk.
* The starter packs get older. An employer that has moved since is named when you press the button.
* On the page nobody reads for you, whichever reader you pick in Set up.

## The tests

They ask no real employer and no real model. Each file runs by itself:

```
python tests/test_page.py
```

`test_browser.py` needs Chrome or Edge. `test_desk.py` and `break_it.py` need the packages in `requirements.txt`. `break_it.py` works in throwaway copies and takes a few minutes.

## Credits

The list of towns comes from [GeoNames](https://www.geonames.org/), under the [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/) licence, and was shortened for Job desk. The typeface is Jost, under the SIL Open Font License 1.1. [CREDITS.txt](CREDITS.txt) has the details.
