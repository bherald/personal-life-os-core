# How I used an ontology to check an AI suggestion

What county is Bloomsburg, Pennsylvania, in? I can look that up in my downloaded copy of Wikipedia. I read it with Kiwix, a program that lets me read it without an internet connection. The article says it’s in Columbia County. That gave me an easy first test for the Personal Life Operating System (PLOS) I’m building. When the AI suggests a connection, can it take me back to the exact passage so I can check it myself?

I added rules for how records can be linked. For example, a daily report can point to a paragraph in Wikipedia. The link also tells me which edition it came from. I call that set of rules an **ontology**. If I download a newer edition later, I can still tell which copy I relied on.

What if I had a stack of research papers to go through? In November 2026, a team used an ontology to organize what their AI found in climate studies. They kept the exact words behind each finding. If I had a question about the result, I’d know where to look. [Read the study](https://aclanthology.org/2026.aacl-long.252/)

Here’s what happened when we tried it. The AI proposed a link from a daily report to the Bloomsburg passage. We sent it twice and got the same entry back. I could follow the link and compare the text with what a regular library search turned up. It matched. In a separate test, we reached the archive with internet access blocked.

I’d like to do the same with a video or one of my files. If the AI points me to something, I want to open the original. We started with 12K records and checked for duplicates. The daily report gives me a way to see whether the system is using those records. In one trial, it counted two lookups and two saved suggestions, with no errors.

Family history is where I’d like to use this next. If a search turns up a census page, I want to see whether the names and ages fit the family I’m researching. In one test, we opened a source record and prepared a proposed change. I could weigh the evidence before deciding whether to update the tree.

For the next test, I’ll run the same searches first the usual way, then with the new links. If I move a note to another folder, can I still find the same words? Can I see what I relied on before a correction? Will I know when a source goes away? I want to see which way gets me to the evidence sooner and whether I still get the right answer.

[Try the standalone ontology walkthrough](README.md).
