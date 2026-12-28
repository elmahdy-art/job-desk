# Tested and not tested

This page says what was measured, what nobody has tried yet, where the desk stops, and how to run its tests.

## What was measured

| What | Number | Where it comes from |
|---|---|---|
| Tests | 1,215 | [tests](../tests), the files that start with `test_` |
| Rules broken on purpose, one at a time, to see if a test notices | 1,093, all noticed in the earlier build | [tests/break_it.py](../tests/break_it.py) |
| Towns it knows the place of | 34,260 | [desk/towns.txt](../desk/towns.txt) |
| Real postings it was held against | 2,772 | [real-postings.md](real-postings.md) |

Some of what came out with the real postings, with no model reading them:

* For 297 of the 2,772 the desk couldn't tell the country, mostly because they say "Remote" or name a region like "EMEA".
* Of 1,687 postings with a pay, 947 don't say if it is for a year, a month or an hour. The desk shows that pay and doesn't compare it.
* An invented manager in Washington DC got 307 postings that fit by title and place. Four of them were in another country.

How well real AIs read is in [Letting an AI read](letting-an-ai-read.md).

## What was not tested

**Other computers and browsers**

* A Mac or Linux. Everything ran on one Windows 11 computer, with Python 3.13 and 3.14, the chats too. That goes for the launch agent of "Look for me" too: the tests only play the program of macOS that takes it.
* That Claude Code and Codex end with the desk on a Mac or on Linux. There a small helper does that, and it has never run.
* Firefox and Safari. The page was tried in Chrome, and parts of it in Edge.
* A real screen reader. The tests check that every field and button has a name and that the keyboard is enough.

**AIs**

* "Set me up" in a real chat from start to end, in Claude Code or in Codex. [In Claude Code or Codex](in-claude-code-or-codex.md) says what was tried. On Windows the guard for Claude Code was built and tried with Git Bash installed, and nobody knows if it works without.
* The window of the ChatGPT app with the desk in it. Nobody has looked at how it asks if you trust the folder, and at what it shows before the four things that need your yes.
* Codex with a server that somebody really uses. A small one was made for trying it out, and the guard refused it.
* An AI with a key, and a model on your computer. They were only played by a script, the way their public pages describe them. So the tokens the page names before a press are measured for Claude Code and Codex only.
* Codex with a real posting, and with the four questions as they are now. It read the 27 invented postings once, before that.
* How well an AI reads real postings, which are longer than the invented ones. Only ten were tried. On 27 December 2026 Claude Code with Claude Haiku 5.5 read seven for an invented designer and three for an invented teacher, and Claude Opus 5.6 read one of them. Another AI compared the answers with the postings afterwards, and no person has. Nothing they said about the place, the pay or commission was false. At first Haiku gave the words of the question back as its quote for the work in four of the ten. With clearer words it did so in one of the ten. The desk doesn't count such an answer and tells the person to check it.
* A search for employers with Codex or with a key. Both were only played by a script. With Claude Code it was tried six times on 27 December 2026, for an invented nurse in Manchester, an invented accountant in Cairo and an invented designer in Washington, DC. It named 55 employers. Two of their job pages did not exist, and three did not answer at that moment. For the nurse it found five employers at most, and none of them had a job that fits. Nobody from these towns has said yet if the names are good ones.

**Job sites**

* Adzuna, USAJOBS and Reed with a real key. A computer plays them in the tests, the way their documents describe them. Whether the three really answer like that, nobody knows yet.
* The job sites with somebody in Germany or France. The five real sites without a key were tried on 26 December 2026 for four invented people: a nurse, a teacher and an accountant in the United Kingdom, and an accountant in Egypt.
* A look by itself that comes late, after the computer was off. How Windows does that is taken from its documentation. One that came on time was tried on 26 December 2026.

## Known limits

**Language, towns and pay**

* The texts of postings are understood in English only, and the page is in English. You can type Arabic, and it stays the way you typed it.
* It knows towns with more than 15,000 people. A job in a smaller one stays on your list with a note.
* Distance is a straight line between the middle of two towns.
* Pay in another currency is shown and not compared.

**Job pages and job sites**

* It can't read the European job pages of Greenhouse.
* NHS Jobs sends only the first lines of a posting. It has next to nothing for Scotland and can't be asked about Northern Ireland, because the health services there post on sites of their own.
* Adzuna and Reed send only the first lines of a posting too, and neither says which of its jobs are remote, so they are only for work at a place. Reed doesn't say what kind of job it is.
* Some of the pay at Adzuna is its own guess. The desk leaves that out and treats the job as one that doesn't post its pay.
* Pay at Adzuna and Reed comes without a period. 10,000 or more is taken for a year and less than 100 for an hour. Pay from India and Brazil is shown and not compared.
* What Adzuna sent is shown for a week. After that it is hidden until the next look, because Adzuna wants its list to be fresh. When the desk looks once a week by itself it stays one day longer, because that look can begin a little late.
* Most jobs on USAJOBS are only for citizens of the United States. The desk says so and doesn't ask you about it.
* Reed shows its terms to whoever signs up, and nobody has read them for this desk. Read them before you use your key.
* Arbeitnow has mostly office and software work. A nurse and a teacher got nothing from it in the try with the real sites.
* The first look at Teaching Vacancies takes about a minute and a half, because the desk reads the whole list. After that it only asks for what is new, and once a week for all of it.
* With ten employers on the same job service a reading takes about ten seconds, because of the pause. The page says how far it is. If a service hangs, it can take 20 seconds for each of its employers.
* The starter packs get older. An employer that has moved since is named when you press the button.

**The desk itself**

* A new posting with a familiar employer and title can stay off the shortlist because you already made a decision. In Today, open “Review postings linked to earlier decisions” to see the current postings. Reviewing one leaves your record unchanged.
* "Take it back" works until you close the desk, also for a name you added on the Job board.
* If you delete the folder while "Look for me" is on, its task stays in Windows. It finds no program to start then, so it does nothing. You can delete it in the Task Scheduler.

**An AI that reads**

* An AI can misread a posting. If it says that the work is something else and quotes the posting for it, the job is ruled out, and you find it with its quote under the reasons. In the rounds with the questions as they are now no job was lost that way that should have stayed.
* An AI reads at most 24,000 letters of a posting.
* A question that went out counts toward your number, also if no usable answer came back.
* An answer can be 4,000 tokens long, with everything the AI thinks before it. One that thinks for longer is cut off, and that answer doesn't count. A model on your own computer gets 16,000.
* What an AI with a key costs is worked out by the desk, from the tokens the AI says it used. For Claude it goes by the list prices of December 2026, and for another AI by the price you put into `.env`. If it doesn't know the price, it doesn't start. The bill can differ.

**An AI that looks for employers**

* A search for employers takes far more than a posting. The four that were measured with Claude Code took between 69,000 and 96,000 tokens. With a key the desk sets the highest cost aside before it asks. Anthropic names no limit for what one web search brings back, so that cost is reckoned with 40,000 tokens for each of up to five searches, more than twice of what was measured. With Claude Opus 5.6 that is more than the $1 a day that Set up starts with, so you have to raise the limit first.
* What an AI finds can be old. It goes by what the search engine has, and an employer can have closed the job since. The number of jobs that fit is always from the job page itself, on the day of the search.
* If you work at a place and would also take a job in another country, a search only looks around your own town.

## The tests

They ask no real employer, no real job site and no real AI, they never start `claude` or `codex`, they never open your `.env`, and they put no task on your computer. One of them lets Windows check such a task without adding it. Each file runs by itself:

```
python tests/test_page.py
```

`test_browser.py` and the files starting with `test_browser_` need Chrome or Edge. `test_desk.py` and `break_it.py` need the packages in `requirements.txt`. `break_it.py` works in throwaway copies and takes a few minutes.
