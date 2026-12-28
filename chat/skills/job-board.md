---
name: job-board
description: Shows what the job sites sent when the desk last looked, who is hiring, and which words each site would get. Use it when they say "job board", ask for jobs beyond the employers they follow, want to look at the job sites now, or want to follow another employer.
---

# Job board

Somebody without an employer in mind can let the desk ask job sites. It asks only the ones they ticked on the page.

1. Run {{board}}. It asks nobody. It shows what came in at the last look: the jobs that fit, the ones that are close by name, who is hiring, and why the others were ruled out.
2. Show them that. Give each job its title as a link, the employer, and the lines the desk prints, and say which day the desk looked. When the desk only says how many more there are on one site, pass on the number and that the page shows them. Don't look for their names.
3. For a new look, **first tell them which site gets which words.** The desk prints that. Then run {{look}} with the mark that stands there<<codex:  and the names of those sites>>. <<claude: Claude Code shows them the command>><<codex: Codex asks them before it runs>>, and their yes to it is the yes. It can take some minutes. After a no, nobody is asked.
4. They decide on a job here the same way as on the morning list, with the letters in brackets and the mark of the tracker.
5. When they ask for more employers, run {{found}}. On the page their own AI can search the web for some, and this shows the ones that answered when the desk asked their job page. It asks nobody. What that AI wrote about them is not shown here, and neither are its other links. The desk says how many of those stand on the page, so pass on the number and say that nobody has checked them. Don't look for them. Only the page starts a new search.
6. To follow an employer, use its name from {{found}}, or ask them for the address of that employer's own job page. Don't look one up and don't guess it. Ask first if they want to follow it. <<claude: Write `{"employer": "..."}` to `my_desk/from_claude.json`, then run {{follow}} with the mark of the answers.>><<codex: Then run {{follow}} with that name or address and the mark of the answers.>> {{Unfollow}} takes that back.

Ticks, keys for a site, and whether the desk searches their field at all are set on the page. You can't change any of that here.
