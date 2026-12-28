# Job desk

Job desk helps one person look for work. You tell it which jobs you would say yes to, where, and for what pay. It asks the employers you name and the job sites you tick for open jobs, puts what fits on a short list, and gives a reason for every job it ruled out. It runs on your own computer, as a page in your browser, and it never applies for a job or sends anything to an employer.

![The Today page. An AI has read the posting of a Staff Nurse, and two quotes from it stand under the job.](docs/today.png)

Every person, employer and job in these pictures is invented. To try the desk as Grace, a nurse in Manchester, type this in its folder:

```
python tests/demo_page.py grace
```

## Try it as an invented person

You need [Python](https://www.python.org/downloads/) 3.13 or newer and nothing else. On GitHub press "Code", then "Download ZIP", unpack it, open a terminal in that folder and type the line above. On Windows 11 a right click in the folder offers "Open in Terminal". If your computer doesn't know `python`, try `python3` or `py`. Open the address it prints in your browser.

Go to Today and press "Get the open jobs", which takes 10 to 20 seconds. Then let an AI read what it can, or press "Not for me" on a job and say what was wrong.

Your computer plays the employers, the job sites and every AI. Nothing is paid, and nothing is kept. Only a starter pack, or an address you paste, asks real job pages. Instead of `grace` you can type `omar`, an accountant in Cairo, or `sam`, a designer in Washington, DC.

## Start it for yourself

```
python open_desk.py
```

The page opens at `http://127.0.0.1:5627/`, which only your computer can reach. Keep the terminal open while you use it.

Fill in Set up. If you have employers in mind, add one in part 6. If not, answer the first question with "No, search my field". Press "Shape my desk", go to Today and press "Get the open jobs".

The desk can read employers whose job page runs on Greenhouse, Lever, Ashby or Workable. The job sites cover parts of the United Kingdom, Germany and France, and elsewhere only remote work. Three more want a free key, and two of them cover the United States. [Where the jobs come from](docs/where-the-jobs-come-from.md) has the list.

## What it does

### Set up

![The Set up page. The first question is if you have employers in mind, and a panel says what the answers change.](docs/set-up.png)

The form asks about your work, the place, the pay, your deal breakers and the employers you follow. You can skip any question. The panel beside it says in plain words what the desk will do with your answers, also when that is less than you asked for. Many fields have a starter pack of employers.

### Today

![Grace said that a job is too far, and the desk suggests a rule: skip jobs more than 5 miles from Manchester.](docs/saying-no.png)

Today lists the jobs that fit, up to the number a day you asked for, with the posted pay and a link to the real posting. You answer with "I'll apply", "Later" or "Not for me". After a no the desk asks what was wrong and suggests one rule, which counts once you add it. What was ruled out is further down, sorted by reason.

### Job board

![The Job board. Beside the jobs stand three job sites, each with a tick box and what it gets to know.](docs/job-board.png)

For when you have no employer in mind. You tick job sites, and "Look now" asks them for your titles. The desk can also look by itself, at a time you pick, and your own AI can search the web for more employers.

### Tracker

![Omar's Tracker. Two things are due, and three jobs stand in its columns.](docs/tracker.png)

What is due comes first. Below it every job stands under Found, Applying, Applied, Interview, Offer or Closed. It is one file, `my_desk/tracker.csv`, that you can open and change in a spreadsheet.

### Memory

![The Memory page, open at the rules. One skips jobs more than 7 miles away, and says after which job it was added.](docs/memory.png)

Memory keeps what you look for, your rules, a page for each employer you dealt with and a log of the days it read. These are text files, and searching them uses no AI.

## An AI can read for you

Without one the desk goes by the title, the place, the kind of job and the pay, and you read the postings. For help with that, pick Claude Code or Codex on the plan you have, an AI you pay by use, or a model on your own computer. The desk says how much there is to read and who pays, and waits for your yes, unless you set a number a day that needs none.

Then each job shows what its posting says about the work and your deal breakers, in quotes, and the desk checks that every quote is there. An AI can misread a posting all the same, so read it yourself before you apply. [Letting an AI read](docs/letting-an-ai-read.md) says how well real ones did.

## What leaves your computer

* The service behind an employer's job page hears which employer you ask for, and nothing about you.
* Most job sites get your titles, and your town or countries. USAJOBS also wants your mail address.
* An AI that reads gets one posting at a time, the questions about it, and your own words for the work and your rules. One that looks for employers gets your field, your titles, and your town or countries.

These never go to a job site or to such an AI: your lowest pay, your rules about pay, and your private answers about a degree, a licence and a work permit.

Codex also reads your own file `AGENTS.md`, if you have one. [What leaves your computer](docs/what-leaves-your-computer.md) has the details.

## In Claude Code or Codex

The desk also runs in a chat. Open this folder in Claude Code or Codex, say that you trust it, and ask for "set me up", "morning list", "job board", "track" or "remember". The AI sees your tracker, your memory and what you type. The desk keeps your pay and your private answers from it, but there are ways around that, and [In Claude Code or Codex](docs/in-claude-code-or-codex.md) names them. Both were tried in short real chats with an invented person.

## What was tested and what was not

1,209 tests pass. 1,093 rules were broken on purpose, one at a time, and a test noticed each one. The desk was also held against [2,772 real postings](docs/real-postings.md), with no AI reading.

Nobody has tried it on a Mac or Linux, in Firefox or Safari, or with a real screen reader. The sites that want a key, an AI you pay by use and a model on your own computer were only played by a script. Real AIs have read ten real postings, and no person has checked what they said.

[Tested and not tested](docs/tested-and-not-tested.md) has the rest and the known limits.

## The rules it keeps

* It never applies for a job and never writes to an employer.
* An unfinished form is not an application. A job counts as applied when you say so, and the desk keeps the day.
* It never reads LinkedIn or Indeed.
* It doesn't ask for your age, gender, religion or health.

## Credits

The list of towns comes from [GeoNames](https://www.geonames.org/), under the [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/) licence, and was shortened. The typeface is Jost. Job desk has nothing to do with the job sites, the US government or the companies behind the AIs. [CREDITS.txt](CREDITS.txt) names them all.
