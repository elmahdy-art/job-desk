# Job Desk

Turn a list of open jobs into a shortlist you can explain.

Grace turns down a nursing job because it’s too far away. Job Desk proposes a five mile limit and shows her the **three other jobs** she would lose. She decides whether to save the rule.

![Grace selects Too far. She can edit the distance, see the effect on three other matches and save the rule or skip just this job.](docs/saying-no.png)

**[See Grace’s decision in four steps](docs/decision.md)** · [My design work](https://elmahdy.art/)

For the interactive replay, download the project ZIP, extract it and open [examples/grace.html](examples/grace.html) in your browser. The replay works offline without Python.

Every person, employer and job in these pictures is invented. Run Grace’s demo from the project folder.

```
python tests/demo_page.py grace
```

## Try it as an invented person

Download the ZIP from GitHub and unpack it. Open a terminal in that folder and run the command above. You need [Python](https://www.python.org/downloads/) 3.13 or newer. Try `python3` or `py` if your computer doesn't recognize `python`. Open the address the terminal prints.

Go to **Today**, press **Get the open jobs**, then find Practice Nurse at Medlockside Practice. Choose **Not for me**, then **Too far**. Try the rule and pause it in **Memory**. The three other jobs come back. Grace's original decision stays.

Try `sam` for a designer in Washington, DC or `omar` for an accountant in Cairo. The demo uses temporary data, fictional listings and simulated AI. It costs nothing. Starter packs and addresses you paste can contact real job pages.

## Start it for yourself

```
python open_desk.py
```

Keep the terminal open. The desk runs on your computer at `http://127.0.0.1:5627/`. It works without AI and it never applies for a job or sends anything to an employer.

In **Set up**, name employers or choose “No, search my field”. Select **Shape my desk** to save. Choose the sites you want on **Job board** and get your shortlist on **Today**.

Job Desk reads employer pages on Greenhouse, Lever, Ashby and Workable. Job site coverage varies by country. Some services require a free key. [Check the sources for your country](docs/where-the-jobs-come-from.md).

## What it does

### Set up

![The first of four steps asks Grace what kind of work she wants. The panel beside it shows what her answers change.](docs/set-up.png)

Move through four steps or choose **Show all**. Set your titles, location, pay, deal breakers, sources and optional reader. Save at any step.

### Today

![Grace’s shortlist starts with the job title, employer, salary and three decisions. The optional AI review opens separately.](docs/today.png)

Choose "I'll apply", "Later" or "Not for me". Today shows what was ruled out and why. Open the earlier decisions section to review current postings that match jobs you already considered.

### Job board

![Grace can choose which job sites to check and see what information each one receives.](docs/job-board.png)

Search your field, change the sites you follow or schedule a search with **Look for me**. An optional AI search can suggest more employers.

### Tracker

![Omar’s tracker shows upcoming tasks and job cards with employer names in English and Arabic.](docs/tracker.png)

See what's due and move jobs through Found, Applying, Applied, Interview, Offer or Closed. You can also edit `my_desk/tracker.csv` in a spreadsheet.

### Memory

![Grace’s rules show the current five mile limit and the seven mile limit that will apply if she pauses it.](docs/memory.png)

Review the rules you saved, see which distance applies, or pause a rule. Your notes and search history are local text files.

## An AI can read for you

Open **AI review** to see what would be read and what it would cost. The desk asks before reading unless you set an automatic allowance. You can use Claude Code, Codex, a service with a key or a local model.

The desk checks that quoted words appear in the posting. An AI can misread a posting all the same, so read it yourself before you apply. [Reader options and results](docs/letting-an-ai-read.md).

## What leaves your computer

* An employer's job service receives the name of the employer you ask about.
* Most job sites get your titles, and your town or countries. USAJOBS also wants your mail address.
* An AI that reads gets one posting at a time, the questions about it, and your own words for the work and your rules. One that looks for employers gets your field, your titles, and your town or countries.

These never go to a job site or to such an AI: your lowest pay, your rules about pay, and your private answers about a degree, a licence and a work permit.

Codex also reads your own file `AGENTS.md`, if you have one. [What leaves your computer](docs/what-leaves-your-computer.md) explains each connection.

## In Claude Code or Codex

In a trusted Job Desk folder ask for "set me up", "morning list", "job board", "track" or "remember". The assistant sees your tracker, memory and chat. The desk keeps your pay and your private answers from it, but there are ways around that. [Read the chat limits](docs/in-claude-code-or-codex.md). Both were tried in short real chats with an invented person.

## What was tested and what was not

1,215 tests pass. To check whether the tests catch mistakes, 1,093 rules were broken on purpose, one at a time. The tests caught all 1,093. The check against [2,772 real postings](docs/real-postings.md) used no AI reader.

Nobody has tried it on a Mac or Linux, in Firefox or Safari, or with a real screen reader. The sites that want a key, an AI you pay by use and a model on your own computer were only played by a script. Real AIs have read ten real postings, and no person has checked what they said.

[Tests and limitations](docs/tested-and-not-tested.md)

## The rules it keeps

* It never applies for a job and never writes to an employer.
* It counts an application only when you confirm it.
* It never reads LinkedIn or Indeed.
* It doesn't ask for age, gender, religion or health.

## My role

I’m [Mohamed Elmahdy](https://elmahdy.art/), a graphic designer in Washington, DC. I wanted a job seeker to see which openings a rule would hide before accepting it. The shortlist, tracker and memory let you trace a decision back to the job that started it. Claude Code wrote most of the original implementation. Codex helped test and refine the interface.

[See my portfolio](https://elmahdy.art/) · [Contact me](https://elmahdy.art/contact)

## Credits and license

The [MIT License](LICENSE) covers the code. Fonts and artwork, including screenshots and graphics, are excluded. Jost retains its [SIL Open Font License](page/fonts/OFL.txt). The shortened [GeoNames](https://www.geonames.org/) town list is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Full credits](CREDITS.txt).
