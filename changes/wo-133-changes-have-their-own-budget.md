---
pr: pending
branch: wo/133-changes-have-their-own-budget
---
What a person presses is no longer refused because the page was reading. Changes (POST, PUT, PATCH and DELETE) now have a request allowance of their own, as large as the one for reads: 20 a second and 180 at once per person. Before, "Add a machine" could get "too many requests" right after a page had loaded, and the press was lost. The smaller allowance for action requests, the one for stops, the pause after wrong sign-ins, permissions, the size limit and the audit record are unchanged.
