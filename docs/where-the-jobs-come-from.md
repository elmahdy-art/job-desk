# Where the jobs come from

This page says which employers and job sites the desk can ask, for which countries, and what you need for each of them.

Set up starts with the question if you have employers in mind. If you name them, the desk reads their own job pages. If you don't, it asks job sites for your titles. You can have both, and you can change the answer on any day.

## Employers you name

An employer you name has to have its job page on Greenhouse, Lever, Ashby or Workable. Those are four services that employers use to show their open jobs. To find out, open a job on the employer's own site and press Apply. When the address then has one of the four names in it, paste it into part 6 of Set up. The desk asks that service right away how many open jobs there are.

**Starter packs.** Part 6 offers a few employers for your field in the United States, the United Kingdom and Egypt, 58 of them in all. Each one had at least one open job in that field and country on 23 December 2026. That is the only reason it is in the list, so don't read it as advice. The desk has no tie to these employers. You add a pack with one press and can take anybody out again.

Technology employers use these four job services more than others do, and it shows. There is nobody for Health care or Teaching in the United Kingdom and in Egypt, and nobody for Hospitality in Egypt. The whole list is in [desk/packs.json](../desk/packs.json).

## Job sites

| Site | What it has | Key |
|---|---|---|
| [NHS Jobs](https://www.jobs.nhs.uk/) | Health care in England and Wales, its offices too | none |
| [Teaching Vacancies](https://teaching-vacancies.service.gov.uk/) | Schools and colleges in England, their offices too | none |
| [Himalayas](https://himalayas.app/) | Remote jobs in any field | none |
| [Jobicy](https://jobicy.com/) | Remote jobs in any field, of the last 7 days | none |
| [Arbeitnow](https://www.arbeitnow.com/) | Any field, mostly offices, in the United Kingdom, Germany and France | none |
| [Reed](https://www.reed.co.uk/) | Any field in the United Kingdom | free |
| [Adzuna](https://www.adzuna.com/) | Any field, in 8 countries | free |
| [USAJOBS](https://www.usajobs.gov/) | Jobs with the US government | free |

For work at a place, three of the sites without a key cover parts of the United Kingdom, and Arbeitnow also has Germany and France. Everywhere else those five only have remote jobs. The 8 countries of Adzuna are the United States, the United Kingdom, Canada, Australia, Germany, France, India and Brazil.

The page called Job board lists the sites that suit your answers, each with a tick, and says beside the tick what that site gets to know. Before the first look it shows the exact words that would go out. Then "Look now" asks the sites you ticked, one question a second at each. What each one gets is also in [What leaves your computer](what-leaves-your-computer.md).

**A key** is a kind of password that a site gives you, so that a program may ask it. You get it from the site itself, and the desk works without one. A site that wants a key can't be ticked before you have it, and its row on the Job board says how to get it. You put the key into the file `.env` in this folder, the way `.env.example` shows it, and load the page again. On Windows, see that the file has no hidden .txt behind its name.

This part was built from what the three sites write about themselves, and nobody has tried it with a real key yet.

## What you see

What fits your titles comes first. Jobs with a close name stay apart: a Registered Nurse does the same work as a Staff Nurse, so with one press you can add that name to your titles. Beside the list you see who is hiring, and below it what was ruled out and why. You decide on a job with the same three buttons as on Today.

When the desk also searches your field, the best jobs of the job sites are on Today too. Each one says where it was found. The others stay on the Job board. Today has a main list and a For now list. The second one is for jobs that would do for the moment, because of their kind or because they pay less than you want.

## Places to look yourself

Everybody sees a short list of job sites that the desk doesn't read, for the United States, the United Kingdom and Egypt. You see the ones for your country and your field. Somebody opened each of them on the day the page names. It is no advice. All 62 are in [desk/look_yourself.json](../desk/look_yourself.json), and you can change that file. The big sites of Egypt, Wuzzuf and Bayt, are not in it, because they don't let a program in, so they could not be opened when the list was made.

The desk never reads LinkedIn or Indeed. An AI can name them, and then they are links for you.

Your own AI can also look on the web for employers near you. [Letting an AI read](letting-an-ai-read.md) says how.

## Two more ways to look around

`python tests/demo_page.py sam --keys` shows the Job board of an invented designer in Washington, DC who has a key for the sites that want one. The keys are played, and your own are never used there. `python tests/demo_page.py grace --by-itself` looks as if the desk had looked by itself this morning. The scheduler is played too, so the demo puts no task on your computer.
