# Letting an AI read

This page says which AI can read postings for you and what it costs, how well real ones did, and how your AI can look for employers. The desk works without one. Then it goes by the title, the place, the kind of job and the pay, and lists what is left for you to check.

## Which AI, and who pays

Part 7 of Set up offers Claude Code on your Claude plan, Codex on your ChatGPT plan, Claude with a key, another AI with a key, a model on your own computer, or nobody. Under your choice it says who pays and what you need first. For Codex you need the command `codex`, or on Windows the ChatGPT app that has it inside. The desk looks in both places. A key goes into the file `.env` in this folder, the way `.env.example` shows it, and never on the page.

An AI on your plan is started without any key, so your plan pays and nothing else. If the program says that a key pays, the desk stops. With a key you pay by use, and Set up asks for the most you want to spend in a day. A model on your own computer is free, and it needs a program like LM Studio or Ollama.

What an AI reads and writes is counted in tokens. A token is a bit less than a word, so 1,200 tokens are roughly 900 words. The desk names the number before you agree to anything.

## Reading the postings on Today

If you picked an AI in Set up, Today says how many postings there are to read, roughly how many tokens that takes and who pays. It reads after you press the button with that number on it. Your yes is for that number, for that AI and for that day. In Set up you can name a number of postings a day that needs no question. Then the reading starts as soon as you have pressed a button that asks for open jobs. For a look by itself, with nobody there, there is another number under "Look for me".

Afterwards each job shows what the posting says about the work, your deal breakers and your rules, with quotes, and who read it. If a posting rules its job out, the job moves to the reasons below, with the quote, and the next one takes its place. Once a posting was read, its words count for more than the fields of the listing. The model has to quote the posting, and the desk looks up each quote before it counts. It can't check that the AI understood it, so read a posting yourself before you apply.

You can stop it at any time, and that ends your yes too. What was read stays, and nothing is read twice. If you pay by use, your limit for a day holds.

Which postings the AI gets does not depend on your lowest pay, your rules about pay or your three private answers, because that would tell something about them. So it can read a posting that is not on your list, and leave out one that is. NHS Jobs, Adzuna and Reed send only the first lines of a posting. No AI gets those, and the page says for how many jobs that is so.

With a posting go the questions about it and your own words for the work and for your rules. Your name, your lowest pay, your rules about pay and your private answers don't. [What leaves your computer](what-leaves-your-computer.md) has the exact list.

## Try your AI

Under the choice in Set up one button lets the AI you picked read 27 invented postings. Before you press, the desk says how much that uses and who pays. Afterwards it says how many jobs landed where they belong, how many answers were right, how many quotes are not in the posting, how long it took and what it used. You can stop it, and you can go on using the page while it reads. If you pay by use, you see the most it can cost first, and your limit for a day holds here too. On a plan the desk can't see how much of it a round takes.

**On 27 December 2026 real ones read the 27.** In its last round Claude Code with Claude Opus 5.6 put 26 of the 27 jobs where they belong and gave 206 of 207 right answers, and with Claude Haiku 5.5 25 and 200. With nobody reading it would be 22 jobs. With nearly the same questions Haiku's last six rounds ended between 200 and 204 right answers, so a round of yours can come out differently too. A round took about half a minute and 46,000 tokens.

Codex had one round, with 23 jobs and 196 answers, in two and a half minutes and with 190,000 tokens, because it adds long instructions of its own. Four questions were not clear enough in the first rounds and have other words now. Codex has not seen those yet. The other three kinds were only tried with played ones.

A job has landed when it is on the list where it belongs, and for the right reason. An answer is right when it is the expected one, or when it tells you the same. "No nights away" and silence about it are the same, because neither rules the job out. "Remote" for a job on site is wrong, even if the job stays on your list. An answer without a real quote is never right.

## Find more employers for me

On the Job board, beside the list, is a button for your own AI, if that is Claude Code, Codex or Claude with a key. First a box opens that says what goes out, roughly how many tokens a search takes and who pays. Nothing is sent before you say yes in it, and one yes is one search. Then the AI looks on the web for up to 20 employers near you and up to 8 job sites.

What an AI finds on the web is a suggestion. The desk asks each employer's job page itself before it shows you the name, and says how many of its open jobs fit you. An address that doesn't exist is left out and counted. You follow an employer with one press, and nobody is followed without it.

The desk can only do that for employers on Greenhouse, Lever, Ashby and Workable. The others, and the job sites, are links that nobody has checked. Each one shows its host in plain letters, because an AI that reads the web can be told anything there. The desk never opens these links itself.

## A command for trying a model

There is also a command for trying out how a model reads. It works with the invented postings only, and needs the packages in `requirements.txt`. `python today.py grace` prints Grace's list, with a script in the place of the model, and sends nothing. `python today.py my_desk/profile.json --reader real` goes by your answers. It sends those postings, the questions about them and your own words for a good day's work to the model you picked in Set up, and for Claude it needs an API key. This command can't ask Codex or another AI with a key.
