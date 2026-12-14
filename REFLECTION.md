# What we learned from PolicyDesk

## What worked

Changing the appointment type while keeping the employee’s question identical made the value of context easy to see. It also gave us a useful test. If the citation stayed the same when the appointment required a different provision, we knew where to look. Expanding the initial 12 questions to 60 cases and adding a paraphrase for each helped us catch regressions. The evidence panel made it possible to inspect the passages behind a result.

## What failed and what we changed

Our first demo depended on three examples. Asking about a second job or describing a new child in everyday language exposed gaps. We added phrase patterns and aliases. People also supplied missing dates and got the same clarification again. We added follow-up history, explicit date handling and a way to start a new conversation when the subject changes. Unrecognized wording can still cause repeated clarification.

The most useful result came from testing search separately. The offline router matched all four expected fields on every development example, yet search missed at least one required citation on six of the 32 reworded questions with references. A rule can point straight to a provision that the search engine overlooks. Reporting only the routing score would have hidden that weakness.

API access problems prevented a completed live comparison. The classroom workflow let us demonstrate triage and human review, but it left the quality of generated answers unresolved.

## What we would do differently

We would ask an HR specialist to verify the policy edition and draft labels before expanding the rules. We would reserve new questions from different writers and keep them out of development. We would also test model access early and compare all three live strategies on the same unseen cases.

For a first pilot, we would limit coverage to one verified leave policy. HR would review every missed escalation and check whether each answer follows from its citation. We would compare time spent on manual lookup with assisted lookup, including correction time. Before using real cases, we would add reviewer permissions, a retention policy and a clear owner for escalations.
